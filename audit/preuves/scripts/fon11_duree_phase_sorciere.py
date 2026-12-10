"""FON-11 — La durée de la phase « Nuit — la sorcière » révèle les potions qui lui restent.

Même information que FON-01, par un autre canal. Le moteur n'appelle la sorcière
IA que pour les potions qui lui restent (engine/night.py::resolve_witch_phase).
Avant la correction, la phase durait donc zéro, un ou deux appels d'IA, et le
joueur voyait « Nuit — la sorcière » rester affiché plus ou moins longtemps.

On rejoue la même nuit 2 (loups d'accord, sorcière IA qui refuse ses potions,
donc mêmes morts) avec un appel d'IA qui dure 0,3 s. La partie est lancée par la
session, comme sur le serveur, et on relève le libellé à chaque diffusion : on
mesure ce que voit le navigateur, retard d'affichage compris.

Mise à jour du 10 décembre 2026 : la première version chronométrait seulement les
appels de la sorcière, sur un moteur créé à part. Elle ne pouvait pas voir la durée
minimale ajoutée par la correction (WITCH_PHASE_S, ramenée ici à 1,5 s).
"""
import threading
import time
from unittest import mock

from _commun import setup, verdict

setup()

from django.test.utils import override_settings  # noqa: E402

import game.session as game_session  # noqa: E402
from engine.engine import GameEngine  # noqa: E402
from engine.models import Role  # noqa: E402
from game.session import session  # noqa: E402

LATENCY_S = 0.3
LABEL = "Nuit — la sorcière"


class AI:
    def get_action(self, pid, ctx):
        time.sleep(LATENCY_S)
        if ctx["phase"] == "nuit_loups":
            players = session.engine.state.players.values()
            victim = next(p.id for p in players if p.role == Role.VILLAGEOIS and not p.is_human)
            return {"message": None, "action": {"type": "night_kill_target", "target": victim}}
        return {"message": None, "action": None}


def witch_phase_duration(heal_left, poison_left):
    """Durée pendant laquelle le navigateur affiche « Nuit — la sorcière »."""
    seen, dawn = {}, threading.Event()
    real_start = GameEngine.start

    def start(engine, *args, **kwargs):
        state = real_start(engine, *args, **kwargs)
        state.cycle = 2  # après la première nuit : loups IA consultés, poison proposé à la sorcière
        witch = next(p for p in state.players.values() if p.role == Role.SORCIERE)
        witch.witch_heal_used, witch.witch_poison_used = not heal_left, not poison_left
        return state

    def publish():  # appelé par le thread de diffusion à chaque envoi au navigateur
        if session.active:
            view = session.snapshot()
            seen.setdefault(view["phase_label"], time.monotonic())
            if not view["is_night"]:
                dawn.set()

    with (override_settings(WITCH_PHASE_S=1.5, IDLE_ABANDON_S=60),
          mock.patch.object(GameEngine, "start", start),
          mock.patch.object(game_session, "build_ai_provider", lambda *args, **kwargs: AI()),
          mock.patch.object(session, "publish", publish)):
        session.abandon()
        session.start("preuve", "Alice", Role.VILLAGEOIS)
        if not dawn.wait(20):
            raise SystemExit("la nuit ne s'est pas terminée : mesure impossible")
        session.abandon()
    end = min(t for label, t in seen.items() if not label.startswith("Nuit"))
    return end - seen[LABEL] if LABEL in seen else 0.0


durations = []
for heal_left, poison_left in ((True, True), (True, False), (False, True), (False, False)):
    durations.append(witch_phase_duration(heal_left, poison_left))
    print(f"soin restant={heal_left!s:5} poison restant={poison_left!s:5} : « {LABEL} » affiché {durations[-1]:.2f} s")
session.reset()

verdict(max(durations) - min(durations) > LATENCY_S / 2,
        "à décisions identiques, la durée de la phase de la sorcière indique combien de potions il lui reste")
