"""COUT-03 : fenêtre d'historique calculée par le moteur.

Les annonces du moteur (morts, rôles, votes) sont toujours transmises aux IA ;
les messages des joueurs ne le sont que depuis le début de la veille. La nuit,
les loups ne reçoivent que la concertation en cours.
"""
import random

from engine.context import HISTORY_DAYS, OLDER_DISCUSSIONS_NOTE, build_context, visible_main_log
from engine.engine import GameEngine
from engine.models import Phase, Role
from engine.roster import new_game


def _play_days(state, days):
    """Ajoute `days` jours : lever du jour (repéré comme le fait le moteur), deux messages, un vote."""
    for day in range(1, days + 1):
        state.day_log_starts.append(len(state.main_room_log))
        state.main_room_log.append({"author": None, "text": f"☀️ Jour {day}"})
        state.main_room_log.append({"author": "ia_1", "text": f"message de ia_1, jour {day}"})
        state.main_room_log.append({"author": "human", "text": f"message de l'humain, jour {day}"})
        state.main_room_log.append({"author": None, "text": f"🗳️ Votes du jour {day}"})
        state.cycle = day


def test_short_games_keep_the_whole_log():
    state = new_game("Camille", rng=random.Random(1))
    _play_days(state, HISTORY_DAYS)
    assert visible_main_log(state) == state.main_room_log


def test_older_days_keep_only_the_facts_with_a_note():
    state = new_game("Camille", rng=random.Random(1))
    _play_days(state, 5)
    texts = [e["text"] for e in visible_main_log(state)]
    for day in range(1, 6):
        assert f"☀️ Jour {day}" in texts and f"🗳️ Votes du jour {day}" in texts  # tous les faits
    for day in (1, 2, 3):
        assert f"message de ia_1, jour {day}" not in texts  # discussions anciennes retirées
    for day in (4, 5):
        assert f"message de ia_1, jour {day}" in texts and f"message de l'humain, jour {day}" in texts
    assert texts.count(OLDER_DISCUSSIONS_NOTE) == 1
    assert texts.index(OLDER_DISCUSSIONS_NOTE) < texts.index("☀️ Jour 4")


def test_the_real_log_is_never_modified():
    state = new_game("Camille", rng=random.Random(1))
    _play_days(state, 5)
    before = list(state.main_room_log)
    villager = next(p for p in state.players.values() if p.role == Role.VILLAGEOIS)
    build_context(state, villager, [])
    assert state.main_room_log == before  # le front et le moteur gardent tout


def test_context_size_stays_bounded_over_a_long_game():
    state = new_game("Camille", rng=random.Random(1))
    villager = next(p for p in state.players.values() if p.role == Role.VILLAGEOIS)
    sizes = []
    for _ in range(8):
        _play_days(state, 1)
        sizes.append(sum(e["author"] is not None for e in build_context(state, villager, [])["main_room_log"]))
    assert max(sizes) == 2 * HISTORY_DAYS  # 2 messages par jour, jamais plus de deux jours


def test_wolves_only_get_tonight_s_den_at_night():
    state = new_game("Camille", rng=random.Random(1))
    wolf = next(p for p in state.players.values() if p.role == Role.LOUP)
    state.wolf_room_log.append({"author": wolf.id, "text": "concertation de la nuit 1"})
    state.wolf_night_log_start = len(state.wolf_room_log)
    state.wolf_room_log.append({"author": wolf.id, "text": "concertation de la nuit 2"})
    state.phase = Phase.NUIT_LOUPS
    assert [e["text"] for e in build_context(state, wolf, [])["wolf_room_log"]] == ["concertation de la nuit 2"]


def test_engine_marks_each_dawn_and_each_wolf_night():
    class Silent:
        def get_action(self, player_id, context):
            return None

    engine = GameEngine(rng=random.Random(2))
    state = engine.start("Camille", Role.VILLAGEOIS)
    engine.run_night_cycle(Silent())
    assert len(state.day_log_starts) == 1
    assert state.main_room_log[state.day_log_starts[0]]["text"].startswith("☀️ Le jour se lève")
    assert state.wolf_room_log[state.wolf_night_log_start]["text"] == "🌙 Nuit 1"
