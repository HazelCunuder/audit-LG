"""FON-11 — La durée de la phase « Nuit — la sorcière » révèle les potions qui lui restent.

Même information que FON-01, par un autre canal. Le moteur passe en phase
NUIT_SORCIERE (engine/engine.py), puis n'appelle la sorcière IA que pour les
potions qui lui restent (engine/night.py::resolve_witch_phase). Sans potion,
la phase s'achève aussitôt ; avec une ou deux potions, elle dure le temps d'un
ou deux appels d'IA (plusieurs secondes avec un vrai modèle). Le joueur voit
le libellé « Nuit — la sorcière » rester affiché plus ou moins longtemps.

On rejoue la même nuit 2 (loups d'accord, sorcière IA qui refuse ses potions,
donc mêmes morts) avec un appel d'IA qui dure 0,3 s, et on mesure combien de
temps le navigateur affiche « Nuit — la sorcière » avant l'annonce de l'aube.
"""
import random
import time

from _commun import setup, verdict

setup()

import engine.night as night  # noqa: E402
from engine.engine import GameEngine  # noqa: E402
from engine.models import Role  # noqa: E402
from game.session import session  # noqa: E402

LATENCY_S = 0.3


def witch_phase_duration(heal_left, poison_left):
    session.reset()
    engine = GameEngine(rng=random.Random(3))
    state = engine.start("Villageois humain", Role.VILLAGEOIS)
    state.cycle = 2  # après la première nuit : loups IA consultés, poison proposé à la sorcière
    session.engine = engine
    witch = next(p for p in state.players.values() if p.role == Role.SORCIERE)
    witch.witch_heal_used, witch.witch_poison_used = not heal_left, not poison_left
    victim = next(p.id for p in state.players.values() if p.role == Role.VILLAGEOIS and not p.is_human)

    class AI:
        def get_action(self, pid, ctx):
            time.sleep(LATENCY_S)
            if ctx["phase"] == "nuit_loups":
                return {"message": None, "action": {"type": "night_kill_target", "target": victim}}
            return {"message": None, "action": None}

    shown = {}
    real = night.resolve_witch_phase

    def timed(*args, **kwargs):
        shown["label"] = session.snapshot()["phase_label"]  # ce que le navigateur affiche
        start = time.monotonic()
        try:
            return real(*args, **kwargs)
        finally:
            shown["duration"] = time.monotonic() - start  # jusqu'à l'annonce de l'aube

    night.resolve_witch_phase = timed
    try:
        engine.run_night_cycle(AI())
    finally:
        night.resolve_witch_phase = real
    dawn = [e["text"] for e in state.main_room_log if e["author"] is None][-1]
    return shown["label"], shown["duration"], dawn


durations = {}
for heal_left, poison_left in ((True, True), (True, False), (False, False)):
    label, duration, dawn = witch_phase_duration(heal_left, poison_left)
    durations[(heal_left, poison_left)] = duration
    print(f"soin restant={heal_left!s:5} poison restant={poison_left!s:5} : « {label} » affiché "
          f"{duration:.2f} s, puis « {dawn} »")
session.reset()

verdict(durations[(True, True)] > durations[(True, False)] + LATENCY_S / 2
        and durations[(False, False)] < LATENCY_S / 3,
        "à décisions identiques, la durée de la phase de la sorcière indique combien de potions il lui reste")
