import logging
import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

import requests
import urllib3.exceptions

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
# Un quota par minute se libère toujours en moins d'une minute. Au-delà, le
# 429 signale un quota du jour épuisé (attente de plusieurs minutes) : inutile
# d'attendre, on passe au fournisseur suivant.
MAX_RATE_LIMIT_WAIT_S = 60.0
# Temps de réponse (PERF-01). Un tour d'IA dispose de TURN_DEADLINE_S secondes au
# total, tous modèles et fournisseurs confondus ; chaque requête HTTP est limitée
# à HTTP_TIMEOUT_S, et jamais au-delà du temps restant. Avant, les délais
# s'additionnaient (15 s par modèle, attente de 60 s, deuxième passage, puis le
# fournisseur de secours) : un tour en panne pouvait bloquer la partie 4 minutes.
TURN_DEADLINE_S = 20.0
HTTP_TIMEOUT_S = 8.0
# En dessous de ce temps restant, inutile de lancer une requête de plus.
MIN_REQUEST_S = 1.0
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Plafond de jetons produits par réponse, raisonnement compris (COUT-02). Une
# réponse attendue (message de 500 caractères au plus + action) tient en moins
# de 200 jetons ; la marge couvre le raisonnement réduit des modèles qui ne
# peuvent pas le désactiver (gpt-oss en effort « low »).
MAX_OUTPUT_TOKENS = 400

class _BoundedSession(requests.Session):
    """Session dont chaque requête dure au plus son délai, en TOUT (PERF-02).

    Le délai de `requests` porte sur chaque lecture du réseau, pas sur la requête :
    un serveur qui envoie sa réponse au compte-gouttes, un octet toutes les quelques
    secondes, tenait indéfiniment (40 s mesurées pour un délai de 8 s). Ici, le
    corps est lu en flux avec une échéance globale, et chaque lecture est limitée
    au temps restant. Les appels restent `session.post(url, json=…, timeout=…)`.
    """

    def send(self, request, **kwargs):
        timeout = kwargs.get("timeout")
        if kwargs.get("stream") or not isinstance(timeout, (int, float)):
            return super().send(request, **kwargs)
        limit = time.monotonic() + timeout
        response = super().send(request, **{**kwargs, "stream": True})
        try:
            response._content = _read_until(response, limit)  # ce que fait Response.content
        except BaseException:
            response.close()
            raise
        response._content_consumed = True
        response.close()  # rend la connexion au pool : le corps est entièrement lu
        return response


def _response_socket(raw) -> socket.socket | None:
    """Socket d'où se lit le corps de la réponse, ou None si elle est introuvable.

    `connection.sock` (urllib3) suffit tant que la connexion reste ouverte
    (HTTP/1.1). Quand le serveur annonce la fermeture, http.client détache la
    socket de la connexion, mais la lecture continue sur la même socket : on la
    retrouve alors sous la réponse de http.client. Sans socket, chaque lecture
    reste limitée par le délai de `requests`, et la durée totale est dépassée au
    plus d'une lecture."""
    sock = getattr(getattr(raw, "connection", None), "sock", None)
    if sock is None:
        sock = getattr(getattr(getattr(getattr(raw, "_fp", None), "fp", None), "raw", None), "_sock", None)
    return sock if isinstance(sock, socket.socket) else None


def _read_until(response, limit: float) -> bytes:
    """Lit tout le corps de `response` avant l'instant `limit` (horloge monotone).

    `read1` rend la main dès que des octets arrivent, au lieu d'attendre un bloc
    complet : on peut donc vérifier l'échéance entre deux envois du serveur. Le
    délai de la socket est en plus ramené au temps restant avant chaque lecture."""
    raw, body = response.raw, bytearray()
    sock = _response_socket(raw)
    try:
        while True:
            remaining = limit - time.monotonic()
            if remaining <= 0:
                raise requests.Timeout("durée totale de la requête dépassée")
            if sock is not None:
                try:
                    sock.settimeout(remaining)
                except OSError:
                    sock = None  # fermée par http.client : le corps est entièrement reçu
            chunk = raw.read1(8192, decode_content=True)
            if not chunk:
                return bytes(body)
            body += chunk
    except (TimeoutError, socket.timeout, urllib3.exceptions.ReadTimeoutError) as exc:
        raise requests.Timeout("durée totale de la requête dépassée") from exc
    except urllib3.exceptions.ProtocolError as exc:
        raise requests.ConnectionError(exc) from exc
    except urllib3.exceptions.DecodeError as exc:
        raise requests.exceptions.ContentDecodingError(exc) from exc


# Session HTTP partagée par tous les clients (QUAL-05) : chaque partie en créait
# deux nouvelles, jamais fermées. Une seule session réutilise les connexions TLS
# vers Groq et OpenRouter ; son pool de connexions (urllib3) est sûr entre threads.
_SHARED_SESSION = _BoundedSession()


class LLMProviderError(Exception):
    """Base commune : une tentative d'appel à un fournisseur de LLM a échoué
    sur tous ses modèles configurés. Permet à FallbackClient de passer au
    fournisseur suivant sans connaître le type d'erreur précis."""


class OpenRouterError(LLMProviderError):
    pass


class GroqError(LLMProviderError):
    pass


def _parse_model_list(value: str | None) -> list[str]:
    """Découpe une chaîne d'identifiants de modèles séparés par des virgules en liste ordonnée.

    Accepte un seul identifiant, plusieurs séparés par des virgules, ou
    None/vide (aucun modèle configuré). Les espaces autour de chaque
    identifiant sont retirés ; les entrées vides (ex: virgule finale)
    sont ignorées.
    """
    if not value:
        return []
    return [m.strip() for m in value.split(",") if m.strip()]


class _ChatCompletionClient:
    """Base partagée par les clients de fournisseurs LLM "chat completions"
    façon OpenAI (model + messages, header Authorization Bearer) : seuls
    l'URL, les variables d'environnement et le type d'erreur changent d'un
    fournisseur à l'autre (OpenRouter, Groq, ...). Une sous-classe définit
    URL, MODELS_ENV_VAR, API_KEY_ENV_VAR, ERROR_CLS, et éventuellement
    DEFAULT_MODELS (utilisés si la variable d'environnement de modèles est
    absente et qu'aucune liste n'est passée explicitement)."""

    URL: str
    MODELS_ENV_VAR: str
    API_KEY_ENV_VAR: str
    ERROR_CLS: type[LLMProviderError] = LLMProviderError
    DEFAULT_MODELS: tuple[str, ...] = ()
    # Modèles refusés même s'ils sont configurés (voir OpenRouterClient).
    EXCLUDED_MODELS: frozenset[str] = frozenset()
    # Champs ajoutés à chaque requête (préférences propres au fournisseur).
    EXTRA_PAYLOAD: dict = {}

    def _generation_params(self, model: str) -> dict:
        """Paramètres de génération propres au fournisseur et au modèle (COUT-02) :
        plafond de jetons produits et effort de raisonnement minimal."""
        return {}

    def __init__(
        self,
        models: list[str] | None = None,
        timeout: float = HTTP_TIMEOUT_S,
        api_key: str | None = None,
        session=None,
        on_usage=None,
        on_call=None,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        configured = (
            models if models is not None
            else _parse_model_list(os.environ.get(self.MODELS_ENV_VAR)) or list(self.DEFAULT_MODELS)
        )
        self.models = [m for m in configured if m not in self.EXCLUDED_MODELS]
        key = api_key if api_key is not None else os.environ.get(self.API_KEY_ENV_VAR)
        # « OPENROUTER_API_KEY= » (ligne vide de .env.example) compte comme absente.
        self.api_key = (key or "").strip() or None
        self.timeout = timeout
        self.session = session if session is not None else _SHARED_SESSION
        # Rappel optionnel recevant le dict `usage` (jetons) de chaque appel facturé (réponse 200, même coupée).
        self.on_usage = on_usage
        # Rappel optionnel (modèle réellement utilisé, usage) de chaque appel facturé (réponse 200, même coupée).
        self.on_call = on_call
        self._sleep = sleep
        self._clock = clock
        # Attente demandée par le dernier refus pour quota par minute (429), sinon None.
        self._retry_after: float | None = None

    def _post(self, model: str, system_prompt: str, user_content: str, timeout: float | None = None):
        return self.session.post(
            self.URL,
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                # Mode JSON (FON-05) : le fournisseur contraint la génération à un
                # objet JSON valide. OpenRouter ignore ce champ pour les modèles qui
                # ne le gèrent pas ; l'analyse côté serveur (agents/schema.py) reste
                # tolérante à un texte autour.
                "response_format": {"type": "json_object"},
                **self.EXTRA_PAYLOAD,
                **self._generation_params(model),
            },
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout if timeout is None else timeout,
        )

    def _attempt(self, model: str, system_prompt: str, user_content: str, timeout: float | None = None):
        """Retourne le texte de l'assistant, ou None si la tentative a échoué.

        Un statut autre que 200, une réponse 200 au corps inattendu, et une
        erreur réseau (timeout, connexion, ...) levée par l'appel HTTP
        lui-même sont tous traités de façon identique comme une tentative
        échouée.
        """
        try:
            response = self._post(model, system_prompt, user_content, timeout)
        except requests.RequestException:
            return None
        if response.status_code == 429:
            self._retry_after = self._parse_retry_after(response)
            return None
        if response.status_code != 200:
            if self._error_code(response) == "json_validate_failed":
                # Mode JSON : le modèle a produit autre chose qu'un objet JSON, le
                # fournisseur refuse la réponse. Le modèle suivant répond à sa place.
                logger.warning("%s n'a pas produit de JSON valide : modèle suivant.", model)
            return None
        try:
            body = response.json()
            choice = body["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        # Les jetons ont été consommés : on les compte (suivi des coûts, budget de la
        # partie, badge du joueur) même si la réponse est inutilisable.
        self._report_usage(body)
        self._report_call(model, body)
        if not isinstance(content, str):
            return None
        if choice.get("finish_reason") == "length":
            # Réponse coupée par MAX_OUTPUT_TOKENS : le JSON est tronqué, le tour
            # serait perdu. On laisse le modèle suivant répondre. Le journal permet
            # de vérifier en production que le plafond n'est pas trop bas.
            usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
            logger.warning(
                "Réponse de %s coupée par la limite de %d jetons (%s jetons produits) : modèle suivant.",
                model, MAX_OUTPUT_TOKENS, usage.get("completion_tokens", "?"),
            )
            return None
        return content

    def _report_usage(self, body) -> None:
        if self.on_usage is None or not isinstance(body, dict):
            return
        try:
            self.on_usage(body.get("usage"))
        except Exception:
            # Le suivi des coûts ne doit jamais faire échouer un appel au LLM.
            pass

    def _report_call(self, requested_model: str, body) -> None:
        if self.on_call is None or not isinstance(body, dict):
            return
        try:
            # OpenRouter indique le modèle réellement servi, qui peut différer de celui demandé.
            model = body.get("model") if isinstance(body.get("model"), str) else requested_model
            self.on_call(model, body.get("usage"))
        except Exception:
            pass  # l'affichage ne doit jamais faire échouer un appel au LLM

    @staticmethod
    def _error_code(response) -> str | None:
        try:
            return response.json()["error"]["code"]
        except (AttributeError, KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _parse_retry_after(response) -> float | None:
        try:
            return float((getattr(response, "headers", None) or {}).get("retry-after"))
        except (TypeError, ValueError):
            return None

    def _remaining(self, deadline: float | None) -> float | None:
        return None if deadline is None else deadline - self._clock()

    def _try_each_model(
        self, system_prompt: str, user_content: str, deadline: float | None = None
    ) -> tuple[str | None, float | None]:
        """Un passage sur tous les modèles. Retourne (texte, None) au premier
        succès, sinon (None, plus courte attente demandée par un quota par minute).
        Avec une échéance, chaque requête est limitée au temps restant et le
        passage s'arrête quand il ne reste plus assez de temps."""
        shortest_wait = None
        for model in self.models:
            remaining = self._remaining(deadline)
            if remaining is not None and remaining < MIN_REQUEST_S:
                break
            self._retry_after = None
            timeout = None if remaining is None else min(self.timeout, remaining)
            content = self._attempt(model, system_prompt, user_content, timeout)
            if content is not None:
                return content, None
            wait = self._retry_after
            if wait is not None and wait <= MAX_RATE_LIMIT_WAIT_S:
                shortest_wait = wait if shortest_wait is None else min(shortest_wait, wait)
        return None, shortest_wait

    @property
    def missing_configuration(self) -> str | None:
        """Ce qui empêche d'appeler ce fournisseur, ou None s'il est utilisable.

        Le message nomme la variable à corriger : il sert au journal et aux
        contrôles système (game.W001, game.E002)."""
        if self.api_key is None:
            return f"{self.API_KEY_ENV_VAR} vide"
        if not self.models:
            return f"aucun modèle utilisable dans {self.MODELS_ENV_VAR}"
        return None

    @property
    def configured(self) -> bool:
        """Une clé API et au moins un modèle : sinon, inutile d'appeler le fournisseur."""
        return self.missing_configuration is None

    def complete(self, system_prompt: str, user_content: str, deadline: float | None = None) -> str:
        missing = self.missing_configuration
        if missing:
            # COUT-05 : sans clé, chaque requête serait refusée (« Bearer None ») après
            # un aller-retour réseau. On échoue tout de suite, sans rien envoyer.
            raise self.ERROR_CLS(f"{type(self).__name__} non configuré : {missing}")
        content, wait = self._try_each_model(system_prompt, user_content, deadline)
        remaining = self._remaining(deadline)
        # Tous les modèles sont saturés pour quelques secondes (quota par minute) :
        # on attend une fois puis on retente, plutôt que de faire « passer » le
        # joueur. Avec une échéance (en partie), seulement si l'attente et une
        # requête tiennent dans le temps restant ; sinon le fournisseur suivant
        # prend le relais tout de suite (PERF-01).
        if content is None and wait is not None and (remaining is None or wait + MIN_REQUEST_S <= remaining):
            self._sleep(wait)
            content, _ = self._try_each_model(system_prompt, user_content, deadline)
        if content is not None:
            return content

        raise self.ERROR_CLS(f"{type(self).__name__} request failed on all configured models")


class OpenRouterClient(_ChatCompletionClient):
    """Secours quand tous les modèles Groq sont à quota : modèles gratuits
    (« :free ») nommés explicitement.

    RGPD-03 : le pseudo et les messages du joueur partent dans chaque requête.
    - Les routeurs (« openrouter/free », « openrouter/auto ») choisissent un
      modèle et un hébergeur inconnus à l'avance : on ne pourrait pas dire au
      joueur qui reçoit ses données. Ils sont refusés même s'ils sont configurés.
    - `data_collection: deny` demande à OpenRouter de n'utiliser que des
      hébergeurs qui ne conservent pas et n'entraînent pas sur les requêtes.
      Un modèle gratuit sans hébergeur compatible échoue alors, et le client
      passe au modèle suivant.
    Choix validé par le studio le 2026-12-09 : maîtrise des destinataires
    plutôt que nombre maximal de modèles gratuits."""

    URL = OPENROUTER_URL
    MODELS_ENV_VAR = "OPENROUTER_MODELS"
    API_KEY_ENV_VAR = "OPENROUTER_API_KEY"
    ERROR_CLS = OpenRouterError
    # Mêmes modèles que render.yaml et .env.example : sans OPENROUTER_MODELS, une
    # clé seule suffit à activer le secours (QUAL-20), comme pour Groq.
    DEFAULT_MODELS = ("google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free")
    EXCLUDED_MODELS = frozenset({"openrouter/free", "openrouter/auto"})
    EXTRA_PAYLOAD = {"provider": {"data_collection": "deny"}}

    def _generation_params(self, model: str) -> dict:
        # `reasoning.effort: none` désactive le raisonnement des modèles qui en ont un ;
        # OpenRouter compte le raisonnement, même masqué, dans `max_tokens`.
        return {"max_tokens": MAX_OUTPUT_TOKENS, "reasoning": {"effort": "none"}}


class GroqClient(_ChatCompletionClient):
    """Fournisseur principal : API compatible OpenAI, palier gratuit sans carte
    bancaire. Chaque modèle a son propre quota (environ 1000 requêtes par jour
    et 8000 jetons par minute), d'où une liste de plusieurs modèles."""

    URL = GROQ_URL
    MODELS_ENV_VAR = "GROQ_MODELS"
    API_KEY_ENV_VAR = "GROQ_API_KEY"
    ERROR_CLS = GroqError
    DEFAULT_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")

    def _generation_params(self, model: str) -> dict:
        # `max_tokens` est déprécié chez Groq au profit de `max_completion_tokens`.
        # L'effort de raisonnement n'est accepté que par les modèles qui raisonnent,
        # avec des valeurs propres à chaque famille : on ne l'envoie qu'à celles-ci.
        params = {"max_completion_tokens": MAX_OUTPUT_TOKENS}
        name = model.lower()
        if "gpt-oss" in name:
            params["reasoning_effort"] = "low"  # ne peut pas être désactivé
        elif "qwen3" in name:
            params["reasoning_effort"] = "none"
        return params


class FallbackClient:
    """Enchaîne plusieurs clients `complete()` : si le premier échoue (tous
    ses modèles épuisés), tente le suivant. Sert à ajouter un fournisseur de
    secours indépendant (ex: OpenRouter) quand tous les modèles du premier
    fournisseur (Groq) sont à quota."""

    def __init__(self, clients: list, clock=time.monotonic):
        if not clients:
            raise ValueError("FallbackClient needs at least one client")
        self.clients = clients
        self._clock = clock

    def complete(self, system_prompt: str, user_content: str, deadline: float | None = None) -> str:
        error: LLMProviderError | None = None
        for client in self.clients:
            if deadline is not None and deadline - self._clock() < MIN_REQUEST_S:
                break  # échéance du tour atteinte : inutile d'essayer le fournisseur suivant
            try:
                if deadline is None:
                    return client.complete(system_prompt, user_content)
                return client.complete(system_prompt, user_content, deadline=deadline)
            except LLMProviderError as exc:
                error = exc
        raise error or LLMProviderError("échéance du tour d'IA atteinte avant tout appel")


# Tour de jeu en cours (PERF-02) : tous les appels faits dans un même tour, relances
# comprises, partagent la même échéance. Voir `ai_turn` et TurnDeadlineClient.
_CURRENT_TURN: ContextVar[object | None] = ContextVar("ai_turn", default=None)


@contextmanager
def ai_turn(turn_id: object) -> Iterator[None]:
    """Rattache les appels faits dans ce bloc au tour `turn_id` (PERF-02).

    Le même `turn_id` d'un appel à l'autre (relance d'un vote invalide par le
    moteur) prolonge le même tour : la relance n'a que le temps qui reste."""
    token = _CURRENT_TURN.set(turn_id)
    try:
        yield
    finally:
        _CURRENT_TURN.reset(token)


class TurnDeadlineExceeded(Exception):
    """L'échéance du tour est atteinte : aucun appel n'est envoyé (PERF-02).

    Distincte de LLMProviderError : ce n'est pas une panne du fournisseur, elle ne
    doit ni allumer « IA injoignables » ni ouvrir le disjoncteur."""


class TurnDeadlineClient:
    """Donne à chaque tour d'IA une échéance unique de `seconds` secondes (PERF-01).

    L'échéance est transmise à toute la chaîne (modèles, attente sur quota,
    fournisseur de secours) : le tour ne peut pas dépasser ce temps, quelles
    que soient les pannes. Au-delà, l'IA passe son tour (repli du moteur).

    PERF-02 : l'échéance vaut pour le tour, pas pour chaque appel. Les appels
    faits sous le même `ai_turn` (relance anti-fuite d'un loup, relance d'un
    vote invalide) la partagent ; sans tour déclaré, chaque appel a la sienne.
    """

    def __init__(self, client, seconds: float = TURN_DEADLINE_S, clock=time.monotonic):
        self._client = client
        self.seconds = seconds
        self._clock = clock
        self._deadlines: dict[object, float] = {}
        self._lock = threading.Lock()

    def _deadline(self) -> float:
        now = self._clock()
        turn = _CURRENT_TURN.get()
        if turn is None:
            return now + self.seconds
        with self._lock:
            # Les tours finis depuis longtemps sont oubliés. Une relance suit son
            # tour de quelques millisecondes : elle retrouve toujours son échéance.
            for old in [t for t, d in self._deadlines.items() if d < now - self.seconds]:
                del self._deadlines[old]
            return self._deadlines.setdefault(turn, now + self.seconds)

    def complete(self, system_prompt: str, user_content: str) -> str:
        deadline = self._deadline()
        if deadline - self._clock() < MIN_REQUEST_S:
            raise TurnDeadlineExceeded(f"échéance du tour de {self.seconds:.0f} s atteinte")
        return self._client.complete(system_prompt, user_content, deadline=deadline)


# Budget de jetons d'une partie (COUT-01). Une partie normale consomme moins de
# 60 000 jetons d'entrée (mesuré avec audit/preuves/scripts/cout_mesure_partie.py,
# débat plafonné) et moins de 30 000 jetons de sortie : le budget par défaut ne
# gêne pas le jeu, il arrête seulement une dérive (boucle, modèle bavard).
DEFAULT_TOKEN_BUDGET = 150_000

# Quota gratuit de Groq (COUT-06) : 200 000 jetons par jour et par modèle, pour les
# 3 modèles par défaut (documentation de Groq consultée le 10 décembre 2026).
GROQ_FREE_DAILY_TOKENS = 3 * 200_000


def default_daily_token_budget(game_budget: int) -> int:
    """Budget quotidien de tout le site par défaut (COUT-06).

    Une nouvelle partie n'est lancée que sous ce seuil, et une seule partie tourne à
    la fois : la dernière peut encore consommer tout son budget de partie. Le seuil
    laisse donc cette marge sous le quota gratuit."""
    return max(0, GROQ_FREE_DAILY_TOKENS - game_budget)


class TokenBudgetExceeded(Exception):
    """Le budget de jetons de la partie est épuisé : aucun appel n'est envoyé.

    Volontairement distincte de LLMProviderError : ce n'est pas une panne du
    fournisseur, l'indicateur « IA injoignables » ne doit donc pas s'allumer.
    """


class TokenBudget:
    """Compte les jetons consommés par une partie, tous fournisseurs confondus."""

    def __init__(self, limit: int = DEFAULT_TOKEN_BUDGET):
        self.limit = limit
        self.used = 0
        self._lock = threading.Lock()

    def record(self, usage) -> None:
        """Ajoute l'`usage` renvoyé par l'API (format OpenAI) au compteur."""
        if not isinstance(usage, dict):
            return

        def count(key: str) -> int:
            value = usage.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0

        total = count("total_tokens") or count("prompt_tokens") + count("completion_tokens")
        with self._lock:
            self.used += total

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit


class BudgetedClient:
    """Enveloppe un client `complete()` : refuse tout appel une fois le budget épuisé.

    Le moteur traite alors l'agent comme s'il ne répondait pas : il passe son
    tour au débat et reçoit un vote d'office. La partie continue sans coût.
    """

    def __init__(self, client, budget: TokenBudget):
        self._client = client
        self.budget = budget

    def complete(self, system_prompt: str, user_content: str) -> str:
        if self.budget.exhausted:
            raise TokenBudgetExceeded(
                f"budget de {self.budget.limit} jetons atteint ({self.budget.used} consommés)"
            )
        return self._client.complete(system_prompt, user_content)
