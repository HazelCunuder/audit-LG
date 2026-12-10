"""Implémentations de `engine.provider.ActionProvider` côté front.

- HumanProvider   : bloque le thread moteur jusqu'à ce que l'humain réponde
                    (via WebSocket) ou que son délai expire (-> None = repli).
- FakeAIProvider  : IA scriptée locale (FAKE_AI=1) pour tester sans clé API.
- RouterProvider  : aiguille chaque appel du moteur vers l'humain ou l'IA.
"""

from __future__ import annotations

import logging
import random
import threading
import time
import uuid

from agents.moderation import is_blocked
from engine.models import MAX_MESSAGE_LEN, Phase

logger = logging.getLogger(__name__)

# En dessous, un tour de parole ne laisserait pas le temps d'écrire (FON-04).
MIN_HUMAN_TURN_S = 1.0
BLOCKED_MESSAGE_ERROR = "Ce message ne respecte pas les règles d'usage du jeu : reformule-le sans propos haineux."
NIGHT_PHASES = {Phase.NUIT_LOUPS.value, Phase.NUIT_SORCIERE.value}


class HumanProvider:
    def __init__(self, timeout_s: float, on_change=None, max_consecutive_timeouts: int = 0, on_inactive=None):
        self.timeout_s = timeout_s
        self._on_change = on_change or (lambda: None)
        # SEC-02 : après N délais dépassés d'affilée (0 = jamais), le joueur est
        # considéré comme parti et on_inactive est appelé (abandon de la partie).
        self.max_consecutive_timeouts = max_consecutive_timeouts
        self._on_inactive = on_inactive or (lambda: None)
        self.consecutive_timeouts = 0
        self._cond = threading.Condition()
        self._pending: dict | None = None
        self._response: dict | None = None
        self._answered = False
        self._expired: set[tuple] = set()
        self._cancelled = False

    # --- côté moteur (thread de jeu) -------------------------------------
    def ask(self, key: tuple, pending: dict, timeout_s: float | None = None) -> dict | None:
        """Publie une demande et attend la réponse. None si délai dépassé.

        `timeout_s` peut raccourcir le délai normal (fin du débat, FON-04). Un tour
        raccourci qui expire ne compte pas comme inactivité du joueur (SEC-02)."""
        timeout = self.timeout_s if timeout_s is None else max(0.0, min(timeout_s, self.timeout_s))
        shortened = timeout < self.timeout_s
        with self._cond:
            if self._cancelled or key in self._expired:
                return None
            pending = {
                **pending,
                "id": uuid.uuid4().hex,
                "deadline": time.time() + timeout,
            }
            self._pending = pending
            self._response, self._answered = None, False
        self._on_change()

        with self._cond:
            self._cond.wait_for(lambda: self._answered or self._cancelled, timeout=timeout)
            answered = self._answered
            response = self._response if answered else None
            inactive = False
            if answered:
                self.consecutive_timeouts = 0
            elif not self._cancelled:
                # Une fois le délai dépassé, on ne rattend pas pour la même clé
                # (évite 2 x 75 s lors de la relance du vote, qui réutilise la clé).
                self._expired.add(key)
                if not shortened:
                    self.consecutive_timeouts += 1
                    inactive = 0 < self.max_consecutive_timeouts <= self.consecutive_timeouts
            self._pending = None
        self._on_change()
        if inactive:
            self._on_inactive()  # hors du verrou : l'abandon appelle cancel()
        return response

    def cancel(self) -> None:
        with self._cond:
            self._cancelled = True
            self._cond.notify_all()

    # --- côté WebSocket (thread asyncio) ----------------------------------
    @property
    def pending(self) -> dict | None:
        return self._pending

    def submit(self, request_id: str, payload: dict) -> str | None:
        """Valide la réponse du client. Retourne un message d'erreur, ou None si OK."""
        with self._cond:
            pending = self._pending
            if pending is None or pending["id"] != request_id or self._answered:
                return "Cette demande n'est plus d'actualité."
            response, error = build_response(pending, payload)
            if error:
                return error
            self._response, self._answered = response, True
            self._cond.notify_all()
        return None


def _clean_message(payload: dict) -> str | None:
    text = payload.get("message")
    if not isinstance(text, str):
        return None
    from agents.schema import truncate_message

    # Même règle que pour les IA (COUT-02) : la zone de saisie limite déjà à
    # MAX_MESSAGE_LEN, cette coupe ne sert que de filet de sécurité.
    text = truncate_message(" ".join(text.split()), MAX_MESSAGE_LEN)
    return text or None


def build_response(pending: dict, payload: dict) -> tuple[dict | None, str | None]:
    """Transforme la saisie du client en réponse au format du contrat d'agent.

    Le moteur re-valide de toute façon (« l'IA propose, le moteur valide »),
    mais on refuse tôt une cible hors liste pour pouvoir réafficher le formulaire.
    """
    kind = pending["kind"]
    message = _clean_message(payload) if pending.get("allow_message") else None
    if is_blocked(message):
        # Refusé avant d'atteindre le salon et les fournisseurs d'IA (SEC-07).
        return None, BLOCKED_MESSAGE_ERROR
    target = payload.get("target")
    if target is not None and not isinstance(target, str):
        # SEC-08 : une cible qui n'est pas une chaîne (liste, objet...) est refusée
        # proprement au lieu de faire planter la comparaison avec la liste des cibles.
        return None, "Choisis une cible dans la liste."
    allowed = {t["id"] for t in pending.get("targets", [])}

    if kind == "debate":
        return {"message": message, "action": None}, None

    if kind == "witch_heal":
        if payload.get("accept"):
            if not pending.get("can_accept"):
                return None, "Tu ne peux pas te soigner toi-même."
            return {"message": None, "action": {"type": "witch_heal", "target": pending["victim_id"]}}, None
        return {"message": None, "action": None}, None

    if kind == "witch_poison" and not payload.get("accept"):
        return {"message": None, "action": None}, None

    if kind == "wolf_kill" and target is None:
        # Les loups peuvent discuter avant de désigner une victime : un message seul est valide.
        if not message:
            return None, "Écris un message ou choisis une victime."
        return {"message": message, "action": None}, None

    if target not in allowed:
        return None, "Choisis une cible dans la liste."
    action_type = {"wolf_kill": "night_kill_target", "witch_poison": "witch_poison", "vote": "day_vote"}[kind]
    return {"message": message, "action": {"type": action_type, "target": target}}, None


# ---------------------------------------------------------------------------

_FAKE_LINES = [
    "Je trouve certains comportements bien étranges…",
    "Quelqu'un a quelque chose à se reprocher ici.",
    "Je n'ai pas encore d'avis tranché, mais je surveille.",
    "On devrait écouter ceux qui parlent le moins.",
    "Je vote pour la prudence, ne précipitons rien.",
]


class FakeAIProvider:
    """IA scriptée : réponses plausibles et valides, sans réseau."""

    def __init__(self, rng: random.Random | None = None, delay_s: float = 0.4):
        self.rng = rng or random.Random()
        self.delay_s = delay_s

    def get_action(self, player_id: str, context: dict) -> dict | None:
        time.sleep(self.delay_s)
        others = [p["id"] for p in context["alive_players"] if p["id"] != player_id]
        legal = context.get("legal_action_types") or []
        phase = context["phase"]
        if phase == "nuit_loups":
            wolves = set(context.get("known_wolf_ids") or []) | {player_id}
            targets = [p for p in others if p not in wolves]
            return {"message": "On prend celui-là ?", "action": {"type": "night_kill_target", "target": self.rng.choice(targets)}}
        if "witch_heal" in legal:
            victim = context.get("wolf_target_tonight")
            if victim and victim != player_id and self.rng.random() < 0.5:
                return {"message": None, "action": {"type": "witch_heal", "target": victim}}
            return {"message": None, "action": None}
        if "witch_poison" in legal:
            return {"message": None, "action": None}
        if "day_vote" in legal:
            return {"message": None, "action": {"type": "day_vote", "target": self.rng.choice(others)}}
        message = self.rng.choice(_FAKE_LINES) if self.rng.random() < 0.7 else None
        return {"message": message, "action": None}


class RouterProvider:
    """Aiguille les appels du moteur : joueur humain -> HumanProvider, sinon IA."""

    def __init__(self, engine, ai_provider, human: HumanProvider, stop: threading.Event, on_thinking=None,
                 health: AIHealth | None = None, debate_time_left=None, on_turn=None):
        self.engine = engine
        self.ai = ai_provider
        self.human = human
        self.stop = stop
        self.on_thinking = on_thinking or (lambda name: None)
        self.health = health
        # Secondes restantes du débat en cours (None si inconnu) : borne le tour humain (FON-04).
        self.debate_time_left = debate_time_left or (lambda: None)
        # Appelé au début de chaque tour : le moteur vient d'appliquer le tour précédent
        # (message, changement de phase), l'état est à diffuser (QUAL-18).
        self.on_turn = on_turn or (lambda: None)
        self._turn = 0

    def get_action(self, player_id: str, context: dict) -> dict | None:
        # Partie abandonnée : on répond None tout de suite, le moteur applique ses replis.
        if self.stop.is_set():
            return None
        self.on_turn()
        state = self.engine.state
        player = state.get(player_id)
        if not player.is_human:
            # La nuit, seuls les loups puis la sorcière sont appelés : nommer
            # qui "réfléchit" trahirait leur rôle (un villageois n'est jamais
            # appelé la nuit). Le jour, tout le monde est appelé à chaque
            # phase, donc nommer le joueur ne fuite rien.
            show_name = context["phase"] not in NIGHT_PHASES
            if show_name:
                self.on_thinking(player.pseudo)
            try:
                return self.ai.get_action(player_id, context)
            finally:
                if show_name:
                    self.on_thinking(None)
                health = self.health
                if health is not None and health.budget_exhausted and health.budget_exhausted_at is None:
                    health.budget_exhausted_at = (context["cycle"], context["phase"])

        pending = describe_request(state, player, context)
        key: tuple = (state.cycle, context["phase"], tuple(context.get("legal_action_types") or []))
        if context["phase"] != Phase.JOUR_VOTE.value:
            # Chaque tour de parole ou de concertation est une nouvelle demande : un
            # délai dépassé ne fait que passer ce tour-là. Seule la relance immédiate
            # du vote (même clé) est sautée, pour ne pas attendre deux fois de suite.
            self._turn += 1
            key += (self._turn,)
        if context["phase"] == Phase.JOUR_DEBAT.value:
            # FON-04 : un tour humain ne prolonge pas le débat au-delà de sa durée annoncée.
            time_left = self.debate_time_left()
            if time_left is not None:
                if time_left < MIN_HUMAN_TURN_S:
                    return None  # trop tard pour un tour utile : le joueur passe
                return self.human.ask(key, pending, timeout_s=time_left)
        return self.human.ask(key, pending)


def describe_request(state, player, context: dict) -> dict:
    """Décrit ce qu'on demande à l'humain, pour que l'interface affiche le bon formulaire."""
    phase = context["phase"]
    legal = context.get("legal_action_types") or []
    alive = context["alive_players"]
    others = [p for p in alive if p["id"] != player.id]

    if phase == "nuit_loups":
        mates = set(context.get("known_wolf_ids") or [])
        return {
            "kind": "wolf_kill", "allow_message": True,
            "prompt": "Les loups se réveillent. Concertez-vous et choisissez une victime.",
            "targets": [p for p in others if p["id"] not in mates],
        }
    if "witch_heal" in legal:
        victim_id = context.get("wolf_target_tonight")
        victim = next((p for p in alive if p["id"] == victim_id), None)
        return {
            "kind": "witch_heal", "allow_message": False,
            "prompt": f"{victim['pseudo'] if victim else '?'} a été attaqué par les loups. Utiliser ta potion de vie ?",
            "victim_id": victim_id, "targets": [],
            # Une sorcière ne peut pas se soigner elle-même (règle du moteur).
            "can_accept": victim_id is not None and victim_id != player.id,
        }
    if "witch_poison" in legal:
        return {
            "kind": "witch_poison", "allow_message": False,
            "prompt": "Veux-tu empoisonner quelqu'un cette nuit ?", "targets": others,
        }
    if "day_vote" in legal:
        return {
            "kind": "vote", "allow_message": False,
            "prompt": "Le village doit voter. Qui éliminer ?", "targets": others,
        }
    reply = state.debate_max_rounds and state.debate_round > state.debate_max_rounds
    return {
        "kind": "debate", "allow_message": True,
        "prompt": ("Droit de réponse : dernier mot avant le vote." if reply
                   else "C'est ton tour de parler au village."),
        "targets": [],
    }


class AIHealth:
    """Suit si l'IA est joignable, sans toucher à agents/ ni à engine/.

    Le client lève une LLMProviderError quand TOUS les modèles de TOUS les
    fournisseurs configurés (Groq, puis OpenRouter en repli) ont échoué (quota
    journalier, clé invalide, réseau...). Le fournisseur d'agents avale cette
    erreur en `None`, que le moteur traite comme un simple
    passage : sans ce suivi, le joueur ne verrait que des IA muettes.
    """

    THRESHOLD = 2  # échecs consécutifs avant d'alerter (un raté isolé ne compte pas)
    # Disjoncteur (PERF-01) : une fois l'IA jugée injoignable, les appels échouent
    # tout de suite pendant ce délai au lieu d'attendre chacun l'échéance du tour
    # (20 s). Sans lui, un vote avec 5 IA en panne durait encore 5 × 2 × 20 s.
    COOLDOWN_S = 30.0

    def __init__(self):
        self.consecutive_failures = 0
        # Instant (horloge monotone) avant lequel aucun appel n'est tenté, ou None.
        self.retry_at: float | None = None
        # Budget de jetons de la partie épuisé (COUT-01). Ce n'est pas une panne :
        # le joueur en est informé par un message dédié, pas par « IA injoignables ».
        # Le budget ne se recharge pas : l'indicateur reste vrai jusqu'à la fin.
        self.budget_exhausted = False
        # (cycle, phase) du premier tour d'IA refusé, noté par RouterProvider : permet
        # d'attendre le jour avant de l'afficher si c'est arrivé la nuit.
        self.budget_exhausted_at: tuple[int, str] | None = None
        # Coupe-circuit actif au dernier tour d'IA (IA-03) : les IA sont
        # remplacées par des personnages scriptés, et le joueur doit le savoir.
        self.scripted = False

    @property
    def down(self) -> bool:
        return self.consecutive_failures >= self.THRESHOLD


class MonitoredClient:
    """Enveloppe un client LLM (Groq avec repli OpenRouter, ou OpenRouter seul) et
    alimente AIHealth ; même interface `complete`.

    Fait aussi office de disjoncteur (PERF-01) : quand l'IA est jugée injoignable,
    les appels suivants échouent immédiatement pendant AIHealth.COOLDOWN_S, puis
    un appel d'essai est retenté ; un succès referme le disjoncteur."""

    def __init__(self, client, health: AIHealth, clock=time.monotonic):
        self._client = client
        self._health = health
        self._clock = clock

    def complete(self, system_prompt: str, user_content: str) -> str:
        from agents.client import LLMProviderError, TokenBudgetExceeded

        health = self._health
        if health.retry_at is not None and self._clock() < health.retry_at:
            raise LLMProviderError("IA injoignable : appel suspendu jusqu'au prochain essai")
        try:
            text = self._client.complete(system_prompt, user_content)
        except TokenBudgetExceeded as exc:
            if not self._health.budget_exhausted:
                # Signal pour l'exploitant : une partie qui atteint le budget est anormale.
                logger.warning("Budget de jetons de la partie épuisé, les IA passent leur tour : %s", exc)
            self._health.budget_exhausted = True
            raise
        except LLMProviderError as exc:
            health.consecutive_failures += 1
            if health.down:
                # Journal pour l'exploitant (QUAL-01) : type d'erreur seulement, jamais le
                # prompt. Une seule erreur à l'ouverture du disjoncteur ; un appel d'essai
                # échoué, qui le réarme, n'est qu'un avertissement.
                probe = health.retry_at is not None
                health.retry_at = self._clock() + health.COOLDOWN_S
                logger.log(
                    logging.WARNING if probe else logging.ERROR,
                    "%s : IA injoignable après %d échecs consécutifs de tous les fournisseurs (%s), "
                    "appels suspendus pendant %.0f s",
                    "Appel d'essai échoué" if probe else "Disjoncteur ouvert",
                    health.consecutive_failures, type(exc).__name__, health.COOLDOWN_S,
                )
            raise
        if health.retry_at is not None:
            logger.warning("IA de nouveau joignable : disjoncteur refermé après %d échecs consécutifs",
                           health.consecutive_failures)
        health.consecutive_failures = 0
        health.retry_at = None
        return text


class KillSwitchProvider:
    """Coupe-circuit (COUT-04) : relit le réglage de l'admin avant chaque appel et,
    s'il est coupé, répond avec l'IA scriptée au lieu d'appeler un fournisseur."""

    def __init__(self, ai_provider, fallback_provider, is_enabled, health: AIHealth | None = None):
        self.ai = ai_provider
        self.fallback = fallback_provider
        self.is_enabled = is_enabled
        self.health = health

    def get_action(self, player_id: str, context: dict) -> dict | None:
        enabled = self.is_enabled()
        if self.health is not None:
            # IA-03 : le remplacement n'est plus silencieux (bandeau côté joueur).
            self.health.scripted = not enabled
        if enabled:
            return self.ai.get_action(player_id, context)
        response = self.fallback.get_action(player_id, context)
        # IA-03 : réponse scriptée, marquée pour que le moteur affiche ses votes
        # comme votes par défaut (« (vote par défaut) » dans l'annonce du vote).
        return {**response, "scripted": True} if isinstance(response, dict) else response


def build_ai_provider(state, fake: bool, fake_delay_s: float = 0.4, health: AIHealth | None = None,
                      on_usage=None, on_call=None, token_budget: int | None = None):
    """IA réelle (Groq, avec repli OpenRouter) ou scriptée, selon la configuration.

    `on_usage` (optionnel) reçoit l'usage en jetons de chaque appel LLM facturé ;
    `on_call` (optionnel) reçoit en plus le modèle réellement utilisé."""
    if fake:
        return FakeAIProvider(delay_s=fake_delay_s)
    from agents.client import (
        DEFAULT_TOKEN_BUDGET,
        BudgetedClient,
        FallbackClient,
        GroqClient,
        OpenRouterClient,
        TokenBudget,
        TurnDeadlineClient,
    )
    from agents.provider import AIActionProvider

    # Budget de jetons propre à cette partie (COUT-01) : au-delà, les IA passent
    # leur tour sans appeler le fournisseur (réglage AI_TOKEN_BUDGET, settings.py).
    budget = TokenBudget(DEFAULT_TOKEN_BUDGET if token_budget is None else token_budget)

    def record_usage(usage) -> None:
        budget.record(usage)
        if on_usage is not None:
            on_usage(usage)

    # Groq d'abord (gratuit, modèles choisis), OpenRouter en secours une fois
    # toute la liste GROQ_MODELS à quota. Seuls les fournisseurs dont la clé est
    # renseignée sont appelés (COUT-05) : un fournisseur sans clé refuserait chaque
    # requête après un aller-retour réseau.
    providers = [GroqClient(on_usage=record_usage, on_call=on_call),
                 OpenRouterClient(on_usage=record_usage, on_call=on_call)]
    configured = [c for c in providers if c.configured]
    if not configured:
        # Aucun fournisseur : chaque tour échoue aussitôt, sans requête, et le
        # bandeau « IA injoignables » s'affiche. Signalé aussi par `manage.py check`.
        logger.error("Aucun fournisseur d'IA utilisable (%s) : les IA ne peuvent pas jouer "
                     "(FAKE_AI=1 pour une IA scriptée).",
                     " ; ".join(f"{type(c).__name__.removesuffix('Client')} : {c.missing_configuration}"
                               for c in providers))
        configured = providers[:1]
    client = configured[0] if len(configured) == 1 else FallbackClient(configured)

    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    provider = AIActionProvider(
        # Ordre : disjoncteur → budget → échéance du tour → fournisseurs (PERF-01).
        MonitoredClient(BudgetedClient(TurnDeadlineClient(client), budget), health or AIHealth()),
        {pid: p.pseudo for pid, p in ia.items()},
        {pid: p.role for pid, p in ia.items()},
        {pid: p.personality for pid, p in ia.items()},
    )
    # Le pseudo de l'humain doit rester lisible dans l'historique envoyé aux IA,
    # même une fois l'humain mort (il n'a pas de prompt système, donc pas dans `ia`).
    human = next(p for p in state.players.values() if p.is_human)
    provider.set_player_name("human", human.pseudo)

    from monitoring.killswitch import ai_calls_enabled

    return KillSwitchProvider(provider, FakeAIProvider(delay_s=fake_delay_s), ai_calls_enabled, health)
