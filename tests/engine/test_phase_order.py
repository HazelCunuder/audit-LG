"""FON-15 a : la phase affichée change avant les annonces qui l'ouvrent."""
import random

from engine.engine import GameEngine, GameLoopHooks
from engine.models import GameState, Phase, Player, Role


def make_state(n_villagers=3) -> GameState:
    players = {
        "human": Player(id="human", pseudo="Capucine", is_human=True, role=Role.VILLAGEOIS, personality=None),
        "ia_1": Player(id="ia_1", pseudo="Sarah", is_human=False, role=Role.LOUP, personality=None),
        "ia_2": Player(id="ia_2", pseudo="Benji", is_human=False, role=Role.SORCIERE, personality=None),
    }
    for i in range(n_villagers):
        pid = f"ia_{i + 3}"
        players[pid] = Player(id=pid, pseudo=f"V{i}", is_human=False, role=Role.VILLAGEOIS, personality=None)
    return GameState(players=players, phase=Phase.NUIT_LOUPS, cycle=2)


class Passive:
    """Les loups visent le premier villageois IA, personne d'autre n'agit."""

    def get_action(self, player_id, context):
        if context["phase"] == "nuit_loups":
            return {"message": None, "action": {"type": "night_kill_target", "target": "ia_3"}}
        return {"message": None, "action": None}


def _engine(state):
    engine = GameEngine(rng=random.Random(1), debate_duration_s=0)
    engine.state = state
    return engine


class PhaseRecordingLog(list):
    """Note la phase en cours à chaque annonce du narrateur."""

    def __init__(self, state):
        super().__init__()
        self.state = state
        self.phases = []

    def append(self, entry):
        if entry["author"] is None:
            self.phases.append((entry["text"], self.state.phase))
        super().append(entry)


def test_daybreak_is_announced_under_a_day_phase():
    state = make_state()
    state.main_room_log = PhaseRecordingLog(state)
    _engine(state).run_night_cycle(Passive())
    announcements = dict(state.main_room_log.phases)
    assert announcements["☀️ Le jour se lève, le village se réveille…"] == Phase.JOUR_DEBAT
    assert state.phase == Phase.JOUR_DEBAT


def test_two_player_day_is_shown_as_a_day_not_as_the_witch_night():
    """Avant : « Nuit — la sorcière » restait affiché pendant le jour sans vote."""
    state = make_state(n_villagers=1)
    state.players["ia_2"].alive = False  # sorcière morte : la victime ia_3 n'est pas soignée
    state.main_room_log = PhaseRecordingLog(state)
    engine = _engine(state)
    engine.run_night_cycle(Passive())  # restent Capucine et Sarah, le loup
    assert len(state.alive_ids()) == 2
    engine.run_day_cycle(Passive(), is_time_up=lambda: True)
    shortcut = [phase for text, phase in state.main_room_log.phases if text.startswith("Plus que deux joueurs")]
    assert shortcut and shortcut[0] in (Phase.JOUR_DEBAT, Phase.JOUR_VOTE)


def test_nightfall_is_announced_under_the_night_phase():
    """Avant : « Jour — vote · tour N+1 » pendant « La nuit tombe »."""
    seen = []

    class Hooks(GameLoopHooks):
        def __init__(self, engine):
            self.engine = engine

        def night_falls(self):
            seen.append((self.engine.state.phase, self.engine.state.cycle))

    engine = GameEngine(rng=random.Random(3), debate_duration_s=0)
    engine.start("Capucine")
    engine.play(Passive(), max_cycles=3, hooks=Hooks(engine))
    assert len(seen) >= 2
    assert all(phase == Phase.NUIT_LOUPS for phase, _ in seen)
