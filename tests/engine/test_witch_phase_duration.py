"""FON-11 : la durée de la phase de la sorcière ne trahit pas ses potions."""
import random
import time

import pytest

from engine.engine import GameEngine
from engine.models import GameState, Phase, Player, Role

CALL_S = 0.05     # durée simulée d'un appel d'IA
PHASE_S = 0.3     # durée minimale de la phase de la sorcière


def make_state(witch_is_human=False) -> GameState:
    players = {
        "human": Player(id="human", pseudo="Capucine", is_human=True,
                        role=Role.SORCIERE if witch_is_human else Role.VILLAGEOIS, personality=None),
        "ia_1": Player(id="ia_1", pseudo="Sarah", is_human=False, role=Role.LOUP, personality=None),
        "ia_2": Player(id="ia_2", pseudo="Benji", is_human=False,
                       role=Role.VILLAGEOIS if witch_is_human else Role.SORCIERE, personality=None),
        "ia_3": Player(id="ia_3", pseudo="Ines", is_human=False, role=Role.VILLAGEOIS, personality=None),
        "ia_4": Player(id="ia_4", pseudo="Paul", is_human=False, role=Role.VILLAGEOIS, personality=None),
    }
    # Deuxième nuit : une sorcière IA est consultée pour ses deux potions.
    return GameState(players=players, phase=Phase.JOUR_VOTE, cycle=2)


class SlowPassingProvider:
    """Chaque appel prend CALL_S ; le loup vise Ines, la sorcière ne fait rien."""

    def __init__(self):
        self.phases = []

    def get_action(self, player_id, context):
        self.phases.append(context["phase"])
        time.sleep(CALL_S)
        if context["phase"] == "nuit_loups":
            return {"message": None, "action": {"type": "night_kill_target", "target": "ia_3"}}
        return {"message": None, "action": None}


def witch_phase_duration(state, wait=time.sleep):
    engine = GameEngine(rng=random.Random(1), witch_phase_s=PHASE_S, wait=wait)
    engine.state = state
    provider = SlowPassingProvider()
    original = engine._run_witch_phase

    timing = {}

    def timed(*args):
        started = time.monotonic()
        try:
            return original(*args)
        finally:
            timing["duration"] = time.monotonic() - started

    engine._run_witch_phase = timed
    engine.run_night_cycle(provider)
    return timing["duration"], provider.phases.count("nuit_sorciere")


@pytest.mark.parametrize("heal_used,poison_used,expected_calls", [
    (False, False, 2), (True, False, 1), (False, True, 1), (True, True, 0),
])
def test_an_ai_witch_phase_lasts_the_same_whatever_her_potions(heal_used, poison_used, expected_calls):
    state = make_state()
    witch = state.players["ia_2"]
    witch.witch_heal_used, witch.witch_poison_used = heal_used, poison_used
    duration, calls = witch_phase_duration(state)
    assert calls == expected_calls
    # Avant FON-11 : 0,10 s, 0,05 s ou 0 s selon les potions restantes.
    assert PHASE_S - 0.02 <= duration < PHASE_S + 0.1


def test_a_dead_witch_phase_is_skipped():
    state = make_state()
    state.players["ia_2"].alive = False
    waits = []
    duration, calls = witch_phase_duration(state, wait=waits.append)
    assert calls == 0 and waits == []
    assert duration < 0.05


def test_the_phase_never_shows_the_witch_when_she_is_dead():
    state = make_state()
    state.players["ia_2"].alive = False
    seen = []

    class Recorder(SlowPassingProvider):
        def get_action(self, player_id, context):
            seen.append(state.phase)
            return super().get_action(player_id, context)

    engine = GameEngine(rng=random.Random(1), witch_phase_s=PHASE_S, wait=lambda s: seen.append(state.phase))
    engine.state = state
    engine.run_night_cycle(Recorder())
    assert Phase.NUIT_SORCIERE not in seen


def test_a_human_witch_does_not_wait():
    state = make_state(witch_is_human=True)
    waits = []

    class HumanPasses(SlowPassingProvider):
        pass

    engine = GameEngine(rng=random.Random(1), witch_phase_s=PHASE_S, wait=waits.append)
    engine.state = state
    engine.run_night_cycle(HumanPasses())
    assert waits == []


def test_the_engine_waits_with_the_given_function():
    """Le serveur y branche son événement d'arrêt : un abandon n'attend pas la fin de la phase."""
    state = make_state()
    waits = []
    engine = GameEngine(rng=random.Random(1), witch_phase_s=PHASE_S, wait=waits.append)
    engine.state = state
    engine.run_night_cycle(SlowPassingProvider())
    assert len(waits) == 1 and 0 < waits[0] <= PHASE_S


def test_no_wait_by_default():
    state = make_state()
    waits = []
    engine = GameEngine(rng=random.Random(1), wait=waits.append)
    engine.state = state
    engine.run_night_cycle(SlowPassingProvider())
    assert waits == []
