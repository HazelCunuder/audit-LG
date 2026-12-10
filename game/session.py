"""Partie unique et globale (un seul process, état en mémoire).

Le moteur (`engine.GameEngine`) est synchrone et bloquant : il tourne dans un
thread dédié. Un second thread « observateur » diffuse l'état aux clients
WebSocket dès qu'il change.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import random
import threading
import time
import uuid
from collections import deque

from channels.layers import get_channel_layer
from django.conf import settings

from engine.engine import GameEngine, GameLoopHooks
from engine.models import Camp, Phase, Role
from monitoring.cost import RoundCostTracker
from game.providers import AIHealth, HumanProvider, RouterProvider, build_ai_provider

# QUAL-01 : journal des événements de partie. Jamais de pseudo ni de contenu de
# message : une partie n'y est désignée que par son identifiant aléatoire.
logger = logging.getLogger(__name__)
INTERRUPTED_TEXT = "⚠️ La partie a été interrompue par une erreur du serveur. Tu peux en lancer une nouvelle."

# QUAL-18 : l'état est diffusé quand un changement est signalé (_notify). Ce délai
# n'est qu'un filet de sécurité pour un changement qui n'aurait pas été signalé.
WATCH_FALLBACK_S = 1.0
# Intervalle minimal entre deux diffusions : les changements d'une même rafale
# (début de tour, « X réfléchit », message) partent en un seul envoi.
MIN_PUBLISH_INTERVAL_S = 0.1

# Préfixe du groupe de diffusion : chaque partie a son propre groupe
# (`game-<identifiant>`), pour qu'un onglet resté ouvert sur une ancienne partie
# ne reçoive jamais l'état de la suivante (SEC-01).
GROUP_PREFIX = "game-"
ROLE_LABELS = {Role.LOUP: "Loup-Garou", Role.SORCIERE: "Sorcière", Role.VILLAGEOIS: "Villageois"}
PHASE_LABELS = {
    Phase.NUIT_LOUPS: "Nuit — les loups",
    Phase.NUIT_SORCIERE: "Nuit — la sorcière",
    Phase.JOUR_DEBAT: "Jour — débat",
    Phase.JOUR_VOTE: "Jour — vote",
    Phase.TERMINEE: "Partie terminée",
}
WINNER_LABELS = {Camp.LOUPS: "Les Loups-Garous", Camp.VILLAGEOIS: "Le Village"}
# Titre de l'écran de fin, accordé au sujet (FON-15 : « Le Village gagnent ! »).
WINNER_TITLES = {Camp.LOUPS: "Les Loups-Garous gagnent !", Camp.VILLAGEOIS: "Le Village gagne !"}
NIGHT_PHASES = (Phase.NUIT_LOUPS, Phase.NUIT_SORCIERE)


NO_CALLS = {"model": None, "calls": 0, "total_tokens": 0}


def _add_call(stats: dict, model: str, tokens: int) -> dict:
    return {"model": model, "calls": stats["calls"] + 1, "total_tokens": stats["total_tokens"] + tokens}


def _merge_calls(stats: dict, new: dict) -> dict:
    return {"model": new["model"], "calls": stats["calls"] + new["calls"],
            "total_tokens": stats["total_tokens"] + new["total_tokens"]}


# Garde-fous contre les parties fantômes (SEC-02). Réglables dans les settings
# sans y être obligatoires : la valeur par défaut s'applique si le réglage manque.
DEFAULT_MAX_GAME_DURATION_S = 45 * 60  # au-delà, la partie est abandonnée
DEFAULT_MAX_HUMAN_TIMEOUTS = 3  # délais humains dépassés d'affilée avant abandon (0 = jamais)
DEFAULT_MAX_GAMES_PER_IP_PER_HOUR = 3  # avec de vraies IA ; désactivé (0) avec FAKE_AI
START_WINDOW_S = 3600
# RGPD-04 : durée pendant laquelle une partie terminée reste en mémoire (écran de fin),
# avant d'être effacée. Une partie abandonnée est effacée immédiatement.
DEFAULT_GAME_RETENTION_S = 10 * 60

# FON-13 : codes de fermeture du WebSocket. Quand le serveur coupe la partie de lui-même,
# le code dit pourquoi, et play.js affiche la raison sur l'accueil (`?erreur=`).
CLOSE_FORBIDDEN = 4403  # accès refusé, partie remplacée ou abandonnée par le joueur
CLOSE_INACTIVE = 4410
CLOSE_MAX_DURATION = 4411
CLOSE_ERASED = 4412  # partie terminée, effacée après le délai de conservation


def game_retention_s() -> float:
    return getattr(settings, "GAME_RETENTION_S", DEFAULT_GAME_RETENTION_S)


def _anonymized(engine: GameEngine | None) -> GameEngine | None:
    """Copie de la partie sans aucune donnée personnelle : pseudo de l'humain vidé,
    salons de discussion vides. Restent les identifiants, rôles et états des joueurs.

    La copie est indépendante de l'original : le thread de jeu, qui peut encore
    terminer un appel IA, écrit dans l'original, qui n'est plus référencé par la session.
    """
    if engine is None or engine.state is None:
        return None
    state = engine.state
    copy = GameEngine(debate_duration_s=engine.debate_duration_s)
    copy.state = dataclasses.replace(
        state,
        players={pid: dataclasses.replace(p, pseudo="" if p.is_human else p.pseudo)
                 for pid, p in list(state.players.items())},
        main_room_log=[],
        wolf_room_log=[],
    )
    # La marque « effacée » voyage avec la copie : remplacer le moteur par la copie est
    # une seule affectation, aucun lecteur ne peut voir « effacée » avec l'ancien moteur.
    copy.purged = True
    return copy


def max_game_duration_s() -> float:
    return getattr(settings, "MAX_GAME_DURATION_S", DEFAULT_MAX_GAME_DURATION_S)


def max_human_timeouts() -> int:
    return getattr(settings, "MAX_HUMAN_TIMEOUTS", DEFAULT_MAX_HUMAN_TIMEOUTS)


def max_games_per_ip() -> int:
    """Nombre de parties qu'une même IP peut lancer par heure (0 = pas de limite).

    Par défaut, la limite ne s'applique qu'avec de vraies IA : c'est leur quota
    qu'elle protège. Avec FAKE_AI (développement, tests, preuves d'audit), aucune
    limite, sauf réglage explicite.
    """
    value = getattr(settings, "MAX_GAMES_PER_IP_PER_HOUR", None)
    if value is None:
        return 0 if settings.FAKE_AI else DEFAULT_MAX_GAMES_PER_IP_PER_HOUR
    return value


class StartLimiter:
    """Compte les parties lancées par adresse IP sur une fenêtre glissante d'une heure.

    RGPD-06 : chaque adresse est effacée à la fin de la fenêtre, même si plus personne ne
    vient sur le site. Un seul minuteur suffit : il vise le lancement le plus ancien, puis
    se réarme tant qu'il reste des adresses.
    """

    def __init__(self, window_s: float = START_WINDOW_S):
        self.window_s = window_s
        self._lock = threading.Lock()
        self._starts: dict[str, deque] = {}
        self._timer: threading.Timer | None = None

    def reserve(self, ip: str, limit: int) -> bool:
        """Vérifie la limite et compte le lancement d'un seul geste : deux lancements
        simultanés ne peuvent pas la dépasser. Sans limite, l'adresse n'est pas gardée."""
        if limit <= 0:
            return True
        with self._lock:
            if self._count(ip) >= limit:
                return False
            self._add(ip)
            return True

    def release(self, ip: str) -> None:
        """Annule la dernière réservation de cette adresse (la partie n'a pas été lancée)."""
        with self._lock:
            starts = self._starts.get(ip)
            if starts:
                starts.pop()
                if not starts:
                    del self._starts[ip]

    def allowed(self, ip: str, limit: int) -> bool:
        if limit <= 0:
            return True
        with self._lock:
            return self._count(ip) < limit

    def record(self, ip: str) -> None:
        with self._lock:
            self._add(ip)

    def clear(self) -> None:
        with self._lock:
            self._starts.clear()
            if self._timer:
                self._timer.cancel()
                self._timer = None

    # Les méthodes ci-dessous s'appellent sous self._lock.
    def _count(self, ip: str) -> int:
        self._forget_expired()
        return len(self._starts.get(ip, ()))

    def _add(self, ip: str) -> None:
        self._forget_expired()
        self._starts.setdefault(ip, deque()).append(time.monotonic())
        if self._timer is None:
            self._arm_timer()

    def _forget_expired(self) -> None:
        limit = time.monotonic() - self.window_s
        for ip, starts in list(self._starts.items()):
            while starts and starts[0] <= limit:
                starts.popleft()
            if not starts:
                del self._starts[ip]

    def _arm_timer(self) -> None:
        oldest = min(starts[0] for starts in self._starts.values())
        delay = max(0.0, oldest + self.window_s - time.monotonic())
        self._timer = threading.Timer(delay, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self) -> None:
        with self._lock:
            if threading.current_thread() is not self._timer:
                return  # minuteur annulé par clear() alors qu'il se déclenchait
            self._timer = None
            self._forget_expired()
            if self._starts:
                self._arm_timer()


NIGHT_FALLS_TEXT = "🌙 La nuit tombe, le village s'endort…"


class _SessionLoopHooks(GameLoopHooks):
    """Ce que le serveur ajoute à la boucle du moteur (QUAL-05)."""

    def __init__(self, session: GameSession, gen, engine: GameEngine, stop: threading.Event, say):
        self.session, self.gen, self.engine, self.stop, self.say = session, gen, engine, stop, say

    def _is_current(self) -> bool:
        return self.gen is self.session._gen

    def should_stop(self) -> bool:
        return self.stop.is_set()

    def night_falls(self) -> None:
        self.say(NIGHT_FALLS_TEXT)
        self.session._pause(self.stop)

    def night_ended(self, dead_ids, winner) -> None:
        self.session._notify()  # résultats de la nuit annoncés par le moteur
        if winner is None:
            self.session._pause(self.stop)

    def day_starts(self):
        deadline = time.time() + self.engine.debate_duration_s
        if self._is_current():
            self.session.debate_deadline = deadline
            self.session._notify()
        return lambda: self.stop.is_set() or time.time() >= deadline

    def day_ended(self, eliminated, fallback_used, winner) -> None:
        if self._is_current():
            self.session.debate_deadline = None
            self.session._notify()  # résultat du vote annoncé par le moteur


class GameSession:
    def __init__(self):
        self._lock = threading.Lock()
        # Un seul envoi à la fois : un état plus ancien ne peut pas partir après un plus récent.
        self._publish_lock = threading.Lock()
        # Protège les compteurs d'IA ET le changement de partie (`_gen`) : un appel en retard
        # ne peut pas s'ajouter aux compteurs de la partie suivante (QUAL-29).
        # Toujours pris après self._lock, jamais avant.
        self._stats_lock = threading.Lock()
        # Ce qui suit appartient au serveur, pas à une partie : créé une seule fois ici,
        # jamais remis à zéro par reset() (QUAL-05 : reset() les conservait via getattr).
        # Boucle asyncio du serveur, enregistrée par les consumers (voir publish).
        self.loop: asyncio.AbstractEventLoop | None = None
        # Clients WebSocket connectés ; sans client, la partie est abandonnée après un délai.
        # Remis à zéro explicitement par start() : il compte les onglets de la partie en cours.
        self.clients: int = 0
        # Dernière avancée de la partie en cours (QUAL-25), mise à jour par _notify().
        self.last_progress: float = time.monotonic()
        # Minuteurs (abandon sans client, durée maximale, effacement après la fin) :
        # start() et _run() les annulent explicitement à chaque changement de partie.
        self._idle_timer: threading.Timer | None = None
        self._max_timer: threading.Timer | None = None
        self._purge_timer: threading.Timer | None = None
        # Dernière partie coupée par le serveur : (identifiant, code de fermeture), FON-13.
        self._last_cut: tuple[str | None, int] = (None, CLOSE_FORBIDDEN)
        self.reset()

    def reset(self) -> None:
        """Remet à neuf l'état d'UNE partie. Ne touche ni à la boucle asyncio, ni au
        compteur de clients, ni aux minuteurs, qui appartiennent au serveur (__init__)."""
        self.engine: GameEngine | None = None
        # Vrai si la boucle de jeu s'est arrêtée sur une erreur (QUAL-01).
        self.interrupted = False
        self.owner: str | None = None  # clé de session Django du joueur
        self.human: HumanProvider | None = None
        self.thinking: str | None = None
        self.ai_health = AIHealth()
        # Dernier état « IA injoignables » montré de jour : affiché tel quel la nuit (FON-11).
        self._ai_down_at_dusk = False
        self._new_generation()
        # Identifiant public de la partie courante : nomme son groupe de diffusion et
        # permet aux consumers de vérifier qu'ils parlent bien de cette partie.
        self.game_id: str = uuid.uuid4().hex
        self._stop = threading.Event()
        # Signale au thread de diffusion que l'état a changé (QUAL-18).
        self._dirty = threading.Event()
        self.running = False
        self.debate_deadline: float | None = None
        self._last_payload: str | None = None

    def _new_generation(self) -> None:
        """Change de partie et remet ses compteurs à zéro, d'un seul geste (QUAL-29)."""
        with self._stats_lock:
            self._gen = object()  # identifie la partie courante (les anciens threads s'arrêtent)
            # Modèle utilisé et jetons cumulés de toute la partie (nuits comprises).
            self.ai_stats = dict(NO_CALLS)
            # Ce qui est affiché au joueur pendant la partie : les appels de jour seulement.
            # Les appels de nuit ne sont ajoutés qu'à la fin de la partie (FON-01).
            self._day_ai_stats = dict(NO_CALLS)

    # --- état -------------------------------------------------------------
    @property
    def purged(self) -> bool:
        """Vrai une fois la partie effacée (RGPD-04) : `engine` n'est plus qu'une copie
        anonymisée, sans valeur de jeu (aucune partie active, aucun propriétaire)."""
        return getattr(self.engine, "purged", False)

    def _live_engine(self) -> GameEngine | None:
        """Le moteur de la partie en cours, ou None s'il n'y en a pas ou qu'elle a été effacée."""
        engine = self.engine  # lu une seule fois : une purge peut le remplacer
        if engine is None or engine.state is None or getattr(engine, "purged", False):
            return None
        return engine

    @property
    def active(self) -> bool:
        return self._live_engine() is not None

    @property
    def finished(self) -> bool:
        engine = self._live_engine()
        return engine is not None and engine.current_state().phase == Phase.TERMINEE

    @property
    def group(self) -> str:
        return GROUP_PREFIX + self.game_id

    def is_owner(self, key: str | None) -> bool:
        return self.active and key is not None and key == self.owner

    def close_code(self, game_id: str | None) -> int:
        """Code de fermeture d'un onglet qui suivait la partie `game_id` (FON-13)."""
        cut_id, code = self._last_cut
        return code if game_id is not None and game_id == cut_id else CLOSE_FORBIDDEN

    def is_current(self, game_id: str | None, key: str | None) -> bool:
        """Vrai si la connexion (partie suivie, clé du joueur) concerne la partie en cours
        et appartient à son propriétaire. Vérifié à chaque envoi et à chaque action reçue."""
        return game_id == self.game_id and self.is_owner(key)

    # --- démarrage / arrêt --------------------------------------------------
    def start(self, owner: str, pseudo: str, human_role: Role | None = None) -> bool:
        """Lance une partie. False si la partie en cours appartient à quelqu'un d'autre.

        Le propriétaire peut toujours en relancer une : la sienne est alors arrêtée.
        """
        with self._lock:
            if self.active and self.running and not self._stop.is_set() and owner != self.owner:
                return False
            self._stop.set()  # arrête proprement une éventuelle ancienne partie
            old_human = self.human
            if old_human:
                old_human.cancel()
            old_group = self.group
            self._dirty.set()  # réveille le thread de diffusion de l'ancienne partie, qui s'arrête
            self._cancel_max_timer()
            self._cancel_purge_timer()
            self.reset()
            # Les compteurs de présence et le minuteur d'abandon appartiennent à
            # l'ancienne partie : ses onglets ne doivent pas maintenir celle-ci en vie.
            self._cancel_idle_timer()
            self.clients = 0
            self._close_group(old_group)
            self.owner = owner
            gen, stop = self._gen, self._stop
            self.engine = GameEngine(debate_duration_s=settings.DEBATE_DURATION_S, rng=random.Random(),
                                     witch_phase_s=settings.WITCH_PHASE_S,
                                     wait=lambda seconds: self._wait_witch_phase(stop, seconds))
            state = self.engine.start(pseudo, human_role)
            self.human = HumanProvider(
                settings.HUMAN_TIMEOUT_S, on_change=self._notify,
                max_consecutive_timeouts=max_human_timeouts(),
                on_inactive=lambda: self._abandon_if_current(gen, "joueur inactif", CLOSE_INACTIVE),
            )
            engine = self.engine
            cost_tracker = None if settings.FAKE_AI else RoundCostTracker(lambda: engine.current_state().cycle)
            ai = build_ai_provider(state, fake=settings.FAKE_AI, fake_delay_s=settings.FAKE_AI_DELAY_S,
                                  health=self.ai_health,
                                  token_budget=settings.AI_TOKEN_BUDGET,
                                  on_usage=cost_tracker.record if cost_tracker else None,
                                  on_call=lambda model, usage: self._record_ai_call(gen, model, usage))
            provider = RouterProvider(
                self.engine, ai, self.human, stop,
                on_thinking=lambda name: self._set_thinking(gen, name),
                health=self.ai_health,
                debate_time_left=lambda: self._debate_time_left(gen),
                on_turn=self._notify,
            )
            self.running = True
            self.last_progress = time.monotonic()
            threading.Thread(target=self._run, args=(gen, self.game_id, self.engine, provider, stop), daemon=True, name="game-loop").start()
            threading.Thread(target=self._watch, args=(gen,), daemon=True, name="game-watch").start()
            # SEC-02 : sans aucun client connecté (partie lancée sans ouvrir /jouer/),
            # la partie est abandonnée après le même délai de grâce qu'une déconnexion.
            self._arm_idle_timer()
            # Et quoi qu'il arrive, elle ne dure pas indéfiniment.
            self._max_timer = threading.Timer(max_game_duration_s(), self._abandon_if_current,
                                              args=(gen, "durée maximale atteinte", CLOSE_MAX_DURATION))
            self._max_timer.daemon = True
            self._max_timer.start()
        return True

    def _debate_time_left(self, gen) -> float | None:
        """Secondes restantes du débat de la partie `gen`, ou None hors débat."""
        deadline = self.debate_deadline
        if gen is not self._gen or deadline is None:
            return None
        return deadline - time.time()

    def _set_thinking(self, gen, name) -> None:
        if gen is self._gen:
            self.thinking = name
            self._notify()

    def abandon(self) -> None:
        """Arrête la partie tout de suite et efface ses données (RGPD-04). Le thread de jeu
        peut finir son appel IA en cours, mais son résultat est ignoré. Nouvelle partie permise."""
        with self._lock:
            self._abandon_locked("abandon par le joueur")

    def _abandon_locked(self, reason: str) -> None:
        if self.running:
            logger.info("Partie %s abandonnée : %s", self.game_id, reason)
        self._cancel_idle_timer()
        self._cancel_max_timer()
        self._stop.set()
        if self.human:
            self.human.cancel()
        self.running = False
        self.thinking = None
        self._purge()

    def _purge(self) -> None:
        """RGPD-04 : efface de la mémoire tout ce qui concerne la partie (pseudo, messages,
        rôles, propriétaire) et ferme les onglets qui la suivent encore."""
        self._cancel_purge_timer()
        group = self.group
        self.engine = _anonymized(self.engine)
        self.human = None
        self.owner = None
        self.thinking = None
        self.debate_deadline = None
        self._last_payload = None
        self._new_generation()  # les threads de l'ancienne partie n'agissent plus sur la session
        self._dirty.set()  # le thread de diffusion se réveille et s'arrête
        self._close_group(group)

    def _cancel_purge_timer(self) -> None:
        if self._purge_timer:
            self._purge_timer.cancel()
            self._purge_timer = None

    def _purge_if_current(self, gen) -> None:
        with self._lock:
            if gen is self._gen and not self.running:
                self._last_cut = (self.game_id, CLOSE_ERASED)
                self._purge()

    # --- présence du client -------------------------------------------------
    def client_connected(self, game_id: str | None = None) -> None:
        with self._lock:
            if game_id is not None and game_id != self.game_id:
                return  # connexion à une partie déjà remplacée
            self.clients += 1
            self._cancel_idle_timer()

    def client_disconnected(self, game_id: str | None = None) -> None:
        """Quand le dernier client part, abandonne la partie après un délai de grâce
        (laisse le temps de recharger la page) pour ne pas consommer de jetons dans le vide.

        La déconnexion d'un onglet d'une ancienne partie est ignorée : elle ne doit
        ni décompter ni abandonner la partie en cours."""
        with self._lock:
            if game_id is not None and game_id != self.game_id:
                return
            self.clients = max(0, self.clients - 1)
            if self.clients or not self.running:
                return
            self._arm_idle_timer()

    def _arm_idle_timer(self) -> None:
        """Arme l'abandon automatique de la partie courante (à appeler sous self._lock)."""
        self._cancel_idle_timer()
        timer = threading.Timer(settings.IDLE_ABANDON_S, self._abandon_if_idle, args=(self._gen,))
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _cancel_idle_timer(self) -> None:
        if self._idle_timer:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _cancel_max_timer(self) -> None:
        if self._max_timer:
            self._max_timer.cancel()
            self._max_timer = None

    def _abandon_if_current(self, gen, reason: str, close_code: int) -> None:
        """Abandonne la partie si c'est toujours celle identifiée par `gen`
        (durée maximale atteinte, joueur inactif)."""
        with self._lock:
            if gen is self._gen and self.running:
                self._last_cut = (self.game_id, close_code)  # avant de fermer les onglets
                self._abandon_locked(reason)

    def _abandon_if_idle(self, gen) -> None:
        with self._lock:
            if gen is self._gen and not self.clients:
                self._abandon_locked("aucun client connecté")

    # --- boucle de jeu (thread moteur) --------------------------------------
    @staticmethod
    def _pause(stop) -> None:
        if not stop.is_set():
            stop.wait(settings.PHASE_PAUSE_S)

    def _run(self, gen, game_id, engine, provider, stop) -> None:
        # `game_id` est celui du lancement : self.game_id peut déjà désigner la partie suivante.
        def say(text: str) -> None:
            engine.state.main_room_log.append({"author": None, "text": text})
            self._notify()

        try:
            # Boucle unique du moteur (QUAL-05) : la session n'y ajoute que ses annonces,
            # ses pauses, le chrono du débat et l'arrêt sur abandon.
            engine.play(provider, hooks=_SessionLoopHooks(self, gen, engine, stop, say))
        except Exception:
            # QUAL-01 : sans ce bloc, le thread mourait en silence et l'interface restait figée.
            logger.exception("Partie %s interrompue par une erreur de la boucle de jeu", game_id)
            if gen is self._gen:
                self.interrupted = True
                try:
                    say(INTERRUPTED_TEXT)
                except Exception:
                    logger.exception("Impossible d'annoncer l'interruption de la partie %s", game_id)
        finally:
            with self._lock:
                current = gen is self._gen
                if current:
                    self._cancel_max_timer()
                    self.running = False
                    self.thinking = None
                    # RGPD-04 : l'écran de fin reste disponible un moment, puis tout est effacé.
                    self._cancel_purge_timer()
                    self._purge_timer = threading.Timer(game_retention_s(), self._purge_if_current, args=(gen,))
                    self._purge_timer.daemon = True
                    self._purge_timer.start()
                    if not self.interrupted and engine.state.phase == Phase.TERMINEE:
                        logger.info("Partie %s terminée", game_id)
            if current:
                self.publish()

    def _wait_witch_phase(self, stop: threading.Event, seconds: float) -> None:
        """Attend la fin de la phase de la sorcière, sauf abandon (FON-11).

        Sans potion, elle n'est pas appelée : aucun tour ne signale le changement de
        phase, et « Nuit — la sorcière » s'affichait jusqu'à une seconde plus tard
        (WATCH_FALLBACK_S). Ce retard suffisait à révéler qu'elle n'a plus rien."""
        self._notify()
        stop.wait(seconds)

    # --- diffusion ----------------------------------------------------------
    def _notify(self) -> None:
        """Signale un changement d'état : le thread de diffusion se réveille aussitôt.
        Chaque appel vient d'une avancée de la partie : il sert aussi de témoin de
        progression pour /healthz/ (QUAL-25)."""
        self.last_progress = time.monotonic()
        self._dirty.set()

    def stalled_for(self) -> float:
        """Secondes écoulées depuis la dernière avancée d'une partie en cours, 0 sinon."""
        return time.monotonic() - self.last_progress if self.running else 0.0

    def _watch(self, gen) -> None:
        """Diffuse l'état à chaque changement signalé (QUAL-18), au lieu de le reconstruire
        toutes les 250 ms. Sans signal, une diffusion de secours a lieu chaque seconde."""
        dirty = self._dirty
        while gen is self._gen and self.running:
            dirty.wait(WATCH_FALLBACK_S)
            # Regroupe les changements qui arrivent dans la foulée en un seul envoi.
            time.sleep(MIN_PUBLISH_INTERVAL_S)
            dirty.clear()
            if gen is not self._gen:
                break
            self.publish()

    def publish(self) -> None:
        """Diffuse l'état s'il a changé depuis le dernier envoi."""
        with self._publish_lock:
            self._publish()

    def _publish(self) -> None:
        loop = self.loop
        if not self.active or loop is None or loop.is_closed():
            return  # aucun client connecté : il recevra l'état complet à sa connexion
        game_id = self.game_id
        payload = self.snapshot()
        if game_id != self.game_id:
            return  # une autre partie a démarré pendant la photo : ne rien envoyer au mauvais groupe
        encoded = json.dumps(payload, sort_keys=True)
        if encoded == self._last_payload:
            return
        self._last_payload = encoded
        # Ce code tourne dans un thread de jeu. La couche de canaux en mémoire n'est
        # pas thread-safe : l'envoi doit s'exécuter dans la boucle des consumers
        # (async_to_sync créerait une autre boucle et le réveil serait perdu).
        layer = get_channel_layer()
        asyncio.run_coroutine_threadsafe(
            layer.group_send(GROUP_PREFIX + game_id, {"type": "game.state", "game_id": game_id, "payload": payload}), loop
        )

    def _close_group(self, group: str) -> None:
        """Demande aux sockets d'une partie remplacée ou effacée de se fermer (voir close_code)."""
        loop = self.loop
        if loop is None or loop.is_closed():
            return
        layer = get_channel_layer()
        asyncio.run_coroutine_threadsafe(layer.group_send(group, {"type": "game.closed"}), loop)

    def _record_ai_call(self, gen, model: str, usage: dict | None) -> None:
        """Cumule le modèle et les jetons d'un appel LLM facturé, puis pousse l'état aux clients."""
        usage = usage if isinstance(usage, dict) else {}

        def count(key: str) -> int:
            value = usage.get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0

        total = count("total_tokens") or count("prompt_tokens") + count("completion_tokens")
        engine = self.engine
        at_night = engine is not None and engine.state is not None and engine.state.phase in NIGHT_PHASES
        call = _add_call(NO_CALLS, model, total)
        with self._stats_lock:  # le même verrou que le changement de partie (_new_generation)
            if gen is not self._gen:
                return  # appel d'une ancienne partie, déjà remplacée
            self.ai_stats = _merge_calls(self.ai_stats, call)
            if not at_night:
                self._day_ai_stats = _merge_calls(self._day_ai_stats, call)
        if not at_night:
            self._notify()

    def _public_ai_stats(self, over: bool | None = None) -> dict:
        """Badge de transparence « modèle · jetons » affiché au joueur.

        Pendant la partie, il ne compte que les appels de jour. La nuit, seuls les
        loups IA et la sorcière IA sont appelés : le nombre d'appels, même publié en
        bloc au lever du jour, trahirait si la sorcière vit et ce qu'il lui reste de
        potions (FON-01). Le total, nuits comprises, n'est affiché qu'à la fin de la
        partie, quand tous les rôles sont révélés."""
        if over is None:
            over = self.finished
        with self._stats_lock:
            return dict(self.ai_stats if over else self._day_ai_stats)

    def _public_budget_exhausted(self, state) -> bool:
        """Budget de jetons épuisé, tel que le joueur peut le voir (COUT-01).

        La nuit, seules la sorcière et les loups IA sont appelés : afficher
        l'épuisement au moment exact où il survient révélerait qu'une IA a joué
        cette nuit (même fuite que le compteur d'appels, FON-01). S'il survient
        la nuit, il n'est donc montré qu'au lever du jour ; ensuite, il reste
        affiché jusqu'à la fin de la partie.
        """
        health = self.ai_health
        if not health.budget_exhausted:
            return False
        night = (Phase.NUIT_LOUPS.value, Phase.NUIT_SORCIERE.value)
        is_night_now = state.phase.value in night
        if health.budget_exhausted_at is None:
            return not is_night_now
        cycle, phase = health.budget_exhausted_at
        same_night = phase in night and cycle == state.cycle and is_night_now
        return not same_night

    def snapshot(self) -> dict:
        engine, human = self._live_engine(), self.human  # lus une seule fois : une purge peut les effacer
        if engine is None:
            return {"active": False}
        state = engine.current_state()
        me = next(p for p in state.players.values() if p.is_human)
        over = state.phase == Phase.TERMINEE
        names = {pid: p.pseudo for pid, p in state.players.items()}

        def entry(e: dict) -> dict:
            author = state.players.get(e["author"]) if e["author"] else None
            return {"author": names.get(e["author"]) if e["author"] else None,
                    "author_id": e["author"], "text": e["text"],
                    # Marquage des messages générés par une IA (AI Act art. 50, IA-02).
                    "is_ai": author is not None and not author.is_human}

        wolf_visible = me.role == Role.LOUP

        players = []
        for p in state.players.values():
            # Un loup connaît déjà ses alliés loups (wolf_mates, wolf_log) :
            # cacher leur rôle dans la liste du village ne protège rien, ça
            # oblige juste à recouper avec l'Antre des loups.
            reveal = over or not p.alive or p.id == me.id or (wolf_visible and p.role == Role.LOUP)
            players.append({
                "id": p.id, "pseudo": p.pseudo, "alive": p.alive, "is_me": p.id == me.id,
                "role": p.role.value if reveal else None,
                "role_label": ROLE_LABELS[p.role] if reveal else None,
            })
        pending = human.pending if human else None
        # FON-11 : la nuit, seuls les loups IA et la sorcière IA sont appelés. Un bandeau
        # « IA injoignables » qui s'allume pendant la phase de la sorcière révélait
        # qu'elle venait d'être appelée : la nuit, on garde l'état montré au crépuscule.
        if state.phase in NIGHT_PHASES:
            ai_down = self._ai_down_at_dusk
        else:
            ai_down = self._ai_down_at_dusk = self.ai_health.down
        winner = state.winner
        return {
            "active": True,
            "phase": state.phase.value,
            "phase_label": PHASE_LABELS[state.phase],
            "is_night": state.phase in (Phase.NUIT_LOUPS, Phase.NUIT_SORCIERE),
            "cycle": state.cycle,
            "winner": winner.value if winner else None,
            "winner_label": WINNER_LABELS[winner] if winner else None,
            "winner_title": WINNER_TITLES[winner] if winner else None,
            "i_won": bool(winner) and winner == (Camp.LOUPS if me.role == Role.LOUP else Camp.VILLAGEOIS),
            "me": {
                "id": me.id, "pseudo": me.pseudo, "alive": me.alive, "role": me.role.value,
                "role_label": ROLE_LABELS[me.role],
                "heal_left": me.role == Role.SORCIERE and not me.witch_heal_used,
                "poison_left": me.role == Role.SORCIERE and not me.witch_poison_used,
            },
            "players": players,
            "main_log": [entry(e) for e in list(state.main_room_log)],
            "wolf_log": [entry(e) for e in list(state.wolf_room_log)] if wolf_visible else None,
            "wolf_mates": [p.pseudo for p in state.wolves() if p.id != me.id] if wolf_visible else None,
            "thinking": self.thinking,
            "ai_down": ai_down,
            "ai_budget_exhausted": self._public_budget_exhausted(state),
            # Coupe-circuit actif : personnages scriptés à la place des IA (IA-03).
            "ai_scripted": self.ai_health.scripted,
            "debate_round": state.debate_round if state.phase == Phase.JOUR_DEBAT else 0,
            "debate_max_rounds": state.debate_max_rounds,
            "ai_stats": self._public_ai_stats(),
            "pending": pending,
            "debate_deadline": self.debate_deadline if state.phase == Phase.JOUR_DEBAT else None,
            "running": self.running,
            "interrupted": self.interrupted,
            "human_timeout": settings.HUMAN_TIMEOUT_S,
        }


session = GameSession()
start_limiter = StartLimiter()
