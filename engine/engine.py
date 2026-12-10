from __future__ import annotations

import random
import time
from typing import Callable

from engine import day, night, roster, victory
from engine.models import ActionType, Camp, GameState, Phase, Role
from engine.provider import ActionProvider

# Nombre maximal de manches (nuit + jour) d'une partie. Une partie de 6 joueurs
# se termine bien avant ; c'est un garde-fou contre une boucle sans fin.
MAX_CYCLES = 10


class GameLoopHooks:
    """Points d'accroche de la boucle de partie (QUAL-05).

    Il n'y a qu'une boucle, `GameEngine.play`, utilisée par les tests et par le
    serveur. Le serveur y branche ce qui lui est propre (annonces, pauses entre
    les phases, chrono du débat, arrêt sur abandon) en surchargeant ces méthodes ;
    par défaut, elles ne font rien.
    """

    def should_stop(self) -> bool:
        """Vérifié avant chaque nuit : True arrête la partie (abandon)."""
        return False

    def night_falls(self) -> None:
        """Avant la première nuit, puis entre chaque jour et la nuit suivante."""

    def night_ended(self, dead_ids: list[str], winner: Camp | None) -> None:
        """Après la nuit et la vérification de victoire."""

    def day_starts(self) -> Callable[[], bool] | None:
        """Avant le débat : renvoie la fonction qui dit si le débat est fini
        (None : durée `debate_duration_s` à partir de maintenant)."""
        return None

    def day_ended(self, eliminated: str | None, fallback_used: list[str], winner: Camp | None) -> None:
        """Après le vote et la vérification de victoire."""


class GameEngine:
    """Orchestre une partie complète : cycle de nuit -> vérification de victoire -> cycle de jour -> vérification de victoire."""

    def __init__(
        self,
        debate_duration_s: int = 180,
        rng: random.Random | None = None,
        witch_phase_s: float = 0.0,
        wait: Callable[[float], object] = time.sleep,
    ):
        self.debate_duration_s = debate_duration_s
        self.rng = rng or random.Random()
        # FON-11 : durée minimale de la phase d'une sorcière IA vivante. 0 la désactive
        # (tests du moteur) ; le serveur passe WITCH_PHASE_S. `wait` attend le reste de
        # la phase : le serveur y branche son événement d'arrêt pour ne pas retarder
        # un abandon.
        self.witch_phase_s = witch_phase_s
        self.wait = wait
        self.state: GameState | None = None
        # Posé par game/session.py sur la copie effacée d'une partie terminée (RGPD-04).
        self.purged = False

    def current_state(self) -> GameState:
        """État de la partie en cours. `state` vaut None tant que start() n'a pas été
        appelé (game/session.py le teste) ; le moteur et la session passent par ici
        quand la partie a forcément commencé."""
        if self.state is None:
            raise RuntimeError("Aucune partie en cours : appeler start() d'abord.")
        return self.state

    def start(self, human_pseudo: str, human_role: Role | None = None) -> GameState:
        self.state = roster.new_game(human_pseudo, rng=self.rng, human_role=human_role)
        return self.state

    def run_night_cycle(self, provider: ActionProvider) -> list[str]:
        state = self.current_state()

        # Le village s'endort : la nuit commence, les loups se réveillent
        # en premier et se concertent en privé sur leur victime.
        state.phase = Phase.NUIT_LOUPS
        wolf_target = night.resolve_wolf_phase(state, provider, rng=self.rng)
        state.last_wolf_target = wolf_target
        # Résumé de jour des loups (FON-02) : chaque loup vivant garde la cible de
        # la nuit, au même format que les potions de la sorcière (FON-08).
        for wolf in state.wolves():
            if wolf.alive:
                state.record_night_action(wolf.id, ActionType.NIGHT_KILL_TARGET.value, wolf_target)

        # La sorcière se réveille à son tour, découvre la cible des loups
        # et décide d'utiliser, ou non, sa potion de soin et/ou de poison.
        healed, poisoned_id = self._run_witch_phase(provider, wolf_target)

        # Le village se réveille : on calcule qui est réellement mort
        # cette nuit (soin et poison pris en compte) et on l'annonce.
        dead_ids = night.apply_night_deaths(state, wolf_target, healed, poisoned_id)

        # FON-15 : la phase change avant l'annonce, sinon « Le jour se lève » restait
        # affiché sous « Nuit — la sorcière » jusqu'au début du débat.
        state.phase = Phase.JOUR_DEBAT
        state.day_log_starts.append(len(state.main_room_log))  # COUT-03 : début du jour
        state.main_room_log.append({"author": None, "text": "☀️ Le jour se lève, le village se réveille…"})
        if dead_ids:
            pseudos = ", ".join(state.players[pid].pseudo for pid in dead_ids)
            text = f"{pseudos} est mort cette nuit." if len(dead_ids) == 1 else f"{pseudos} sont morts cette nuit."
        else:
            text = "Personne n'est mort cette nuit."
        state.main_room_log.append({"author": None, "text": text})

        return dead_ids

    def _run_witch_phase(self, provider: ActionProvider, wolf_target: str) -> tuple[bool, str | None]:
        """Phase de la sorcière, à durée constante quand c'est une IA vivante (FON-11).

        Sa durée dépendait du nombre d'appels d'IA (un par potion restante) : un
        joueur loup lisait dans le chrono si la sorcière avait encore ses potions.
        Une sorcière morte est passée : sa mort, et donc son rôle, sont déjà publics.
        Une sorcière vivante sans potion attend comme les autres, sans quoi la phase
        éclair trahirait qu'il ne lui en reste plus. Une sorcière humaine n'attend
        pas : elle est la seule à observer la partie et connaît déjà ses potions.
        """
        state = self.current_state()
        witch = next((p for p in state.players.values() if p.role == Role.SORCIERE and p.alive), None)
        if witch is None:
            return False, None

        state.phase = Phase.NUIT_SORCIERE
        started = time.monotonic()
        result = night.resolve_witch_phase(state, provider, wolf_target)
        if not witch.is_human:
            remaining = self.witch_phase_s - (time.monotonic() - started)
            if remaining > 0:
                self.wait(remaining)
        return result

    def check_and_set_winner(self) -> Camp | None:
        state = self.current_state()
        already_over = state.phase == Phase.TERMINEE
        winner = victory.check_victory(state)
        if winner is not None:
            if not already_over and not state.alive_ids():
                # Cas limite (FON-10) : sans annonce, une victoire du village sans
                # aucun survivant paraissait incohérente au joueur.
                state.main_room_log.append({
                    "author": None,
                    "text": "Plus personne n'est en vie… mais aucun loup ne rôde plus : le village l'emporte.",
                })
            state.phase = Phase.TERMINEE
            state.winner = winner
        return winner

    def run_day_cycle(
        self,
        provider: ActionProvider,
        is_time_up: Callable[[], bool] | None = None,
    ) -> tuple[str | None, list[str]]:
        state = self.current_state()

        if len(state.alive_ids()) == 2:
            # À deux (forcément un loup et un autre joueur), chacun vote contre
            # l'autre : le vote finit toujours à égalité. Débat et vote ne
            # feraient que consommer des appels IA (FON-10).
            state.main_room_log.append({
                "author": None,
                "text": "Plus que deux joueurs en vie : chacun voterait contre l'autre, "
                        "le vote finirait à égalité. Pas de vote aujourd'hui.",
            })
            return None, []

        if is_time_up is None:
            deadline = time.monotonic() + self.debate_duration_s
            is_time_up = lambda: time.monotonic() >= deadline

        # Le village débat publiquement de ce qui s'est passé cette nuit.
        state.phase = Phase.JOUR_DEBAT
        day.run_debate_round_robin(state, provider, is_time_up)

        # Le village vote pour éliminer un suspect (vote obligatoire).
        state.phase = Phase.JOUR_VOTE
        votes, fallback_used = day.collect_votes(state, provider, rng=self.rng)
        eliminated = day.resolve_vote(votes)

        # Comme autour d'une vraie table, les votes sont publics : tout le monde
        # (IA comprises, via le salon principal) peut s'en servir les jours suivants.
        # Un vote attribué d'office par le moteur (pas de réponse valide) est
        # signalé : sans cette mention, un tirage au sort passait pour une
        # décision du joueur, et les IA s'en servaient comme indice (IA-01).
        pseudo = lambda pid: state.players[pid].pseudo
        by_default = set(fallback_used)
        ballots = ", ".join(
            f"{pseudo(voter)} → {pseudo(target)}" + (" (vote par défaut)" if voter in by_default else "")
            for voter, target in votes.items()
        )
        state.main_room_log.append({"author": None, "text": f"🗳️ Votes : {ballots}."})

        if eliminated is not None:
            state.players[eliminated].alive = False
            state.main_room_log.append(
                {"author": None, "text": f"{state.players[eliminated].pseudo} a été éliminé par le vote."}
            )
        else:
            state.main_room_log.append({"author": None, "text": "Égalité : personne n'est éliminé aujourd'hui."})

        return eliminated, fallback_used

    def _night_falls(self, hooks: GameLoopHooks) -> None:
        """FON-15 : la nuit commence avant l'annonce « La nuit tombe », sinon l'écran
        affichait « Jour — vote · tour N+1 » pendant la pause qui la suit."""
        self.current_state().phase = Phase.NUIT_LOUPS
        hooks.night_falls()

    def play(
        self,
        provider: ActionProvider,
        max_cycles: int = MAX_CYCLES,
        hooks: GameLoopHooks | None = None,
    ) -> Camp | None:
        """Joue la partie jusqu'à un vainqueur, `max_cycles` manches ou un arrêt demandé
        par `hooks.should_stop()`. Seule boucle de partie du projet (QUAL-05)."""
        hooks = hooks or GameLoopHooks()
        self._night_falls(hooks)
        winner = self.check_and_set_winner()
        if winner is not None:
            return winner

        for _ in range(max_cycles):
            if hooks.should_stop():
                break
            dead_ids = self.run_night_cycle(provider)
            winner = self.check_and_set_winner()
            hooks.night_ended(dead_ids, winner)
            if winner is not None:
                return winner

            eliminated, fallback_used = self.run_day_cycle(provider, is_time_up=hooks.day_starts())
            winner = self.check_and_set_winner()
            hooks.day_ended(eliminated, fallback_used, winner)
            if winner is not None:
                return winner

            self.current_state().cycle += 1
            self._night_falls(hooks)

        return self.current_state().winner
