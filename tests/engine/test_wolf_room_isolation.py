"""Le salon des loups ne doit jamais atteindre un non-loup, ni le salon principal."""
import random

from engine.engine import GameEngine
from engine.models import Role

WOLF_SECRET = "SECRET-LOUPS"


class RecordingProvider:
    """Les loups parlent en privé la nuit avec un marqueur ; tout le monde
    garde le contexte reçu pour que le test l'inspecte ensuite."""

    def __init__(self):
        self.contexts: list[tuple[str, dict]] = []

    def get_action(self, player_id, context):
        self.contexts.append((player_id, context))
        phase = context["phase"]
        if phase == "nuit_loups":
            target = next(
                p["id"] for p in context["alive_players"]
                if p["id"] != player_id and p["id"] not in context["known_wolf_ids"]
            )
            return {"message": f"{WOLF_SECRET} {player_id}",
                    "action": {"type": "night_kill_target", "target": target}}
        if phase == "jour_vote":
            target = next(p["id"] for p in context["alive_players"] if p["id"] != player_id)
            return {"message": None, "action": {"type": "day_vote", "target": target}}
        return {"message": None, "action": None}


def _play():
    engine = GameEngine(rng=random.Random(3))
    engine.start("Umberto")
    provider = RecordingProvider()
    engine.play(provider, max_cycles=10)
    return engine, provider


def test_wolf_room_text_never_reaches_the_main_room():
    engine, _ = _play()
    assert engine.state.wolf_room_log  # le test est vide de sens sinon
    assert all(WOLF_SECRET not in e["text"] for e in engine.state.main_room_log)


def test_non_wolves_never_receive_the_wolf_room_or_the_wolf_list():
    engine, provider = _play()
    for player_id, context in provider.contexts:
        if engine.state.get(player_id).role == Role.LOUP:
            continue
        assert context["wolf_room_log"] is None
        assert context["known_wolf_ids"] == []
        assert WOLF_SECRET not in repr(context)


def test_wolves_do_receive_the_wolf_room():
    engine, provider = _play()
    assert any(
        context["wolf_room_log"]
        for player_id, context in provider.contexts
        if engine.state.get(player_id).role == Role.LOUP
    )


# --- FON-02 : le salon des loups seulement pendant la nuit des loups -----------

def test_wolf_room_is_only_in_the_wolf_context_during_the_wolf_night():
    import random as _random

    from engine.context import build_context as _build
    from engine.models import Phase as _Phase
    from engine.models import Role as _Role
    from engine.roster import new_game as _new_game

    state = _new_game("Camille", rng=_random.Random(1))
    state.wolf_room_log.append({"author": None, "text": "🌙 Nuit 1"})
    wolf = next(p for p in state.players.values() if p.role == _Role.LOUP)
    expected = {
        _Phase.NUIT_LOUPS: True,
        _Phase.NUIT_SORCIERE: False,
        _Phase.JOUR_DEBAT: False,
        _Phase.JOUR_VOTE: False,
    }
    for phase, visible in expected.items():
        state.phase = phase
        assert (_build(state, wolf, [])["wolf_room_log"] is not None) is visible, phase


def test_each_living_wolf_keeps_the_night_target_for_the_day():
    import random as _random

    from engine.engine import GameEngine
    from engine.models import Role as _Role

    class Silent:
        def get_action(self, player_id, context):
            return None

    engine = GameEngine(rng=_random.Random(2))
    state = engine.start("Camille", _Role.VILLAGEOIS)
    engine.run_night_cycle(Silent())
    target = state.last_wolf_target
    for wolf in state.wolves():
        assert state.night_actions[wolf.id] == [{"cycle": 1, "type": "night_kill_target", "target": target}]
    for player in state.players.values():
        if player.role != _Role.LOUP:
            assert all(a["type"] != "night_kill_target" for a in state.night_actions.get(player.id, []))
