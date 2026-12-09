import time

from django.test import SimpleTestCase, override_settings

from engine.models import Phase, Role
from game.session import session


def wait_until(predicate, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5)
class SessionTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_full_game_runs_to_a_winner_even_if_human_never_answers(self):
        self.assertTrue(session.start("owner", "Alice"))
        self.assertTrue(wait_until(lambda: session.finished and not session.running))
        snap = session.snapshot()
        self.assertEqual(snap["phase"], Phase.TERMINEE.value)
        self.assertIn(snap["winner"], ("loups", "villageois"))
        # Fin de partie : tous les rôles sont révélés.
        self.assertTrue(all(p["role"] for p in snap["players"]))

    @override_settings(HUMAN_TIMEOUT_S=30)
    def test_snapshot_hides_other_roles_and_wolf_room(self):
        # Loup et sorcière sont sollicités dès la première nuit : la partie les attend,
        # donc l'état lu est bien celui d'une partie en cours (rôles pas encore révélés).
        for role in (Role.LOUP, Role.SORCIERE):
            session.start("owner", "Alice", role)
            snap = session.snapshot()
            others = [p for p in snap["players"] if not p["is_me"] and p["alive"]]
            if role == Role.LOUP:
                # Un loup connaît déjà ses alliés : seuls les autres loups sont révélés.
                self.assertTrue(all((p["role"] == "loup") == (p["pseudo"] in snap["wolf_mates"]) for p in others))
            else:
                self.assertTrue(all(p["role"] is None for p in others))
                self.assertIsNone(snap["wolf_log"])

    @override_settings(HUMAN_TIMEOUT_S=30)
    def test_snapshot_marks_messages_written_by_an_ai(self):
        """IA-02 : chaque message du fil indique s'il vient d'une IA (badge 🤖)."""
        self.assertTrue(session.start("owner", "Alice", Role.LOUP))
        state = session.engine.state
        state.main_room_log.append({"author": "human", "text": "moi"})
        state.main_room_log.append({"author": "ia_1", "text": "une IA"})
        log = session.snapshot()["main_log"]
        by_author = {e["author_id"]: e["is_ai"] for e in log}
        self.assertEqual(by_author["human"], False)
        self.assertEqual(by_author["ia_1"], True)
        self.assertTrue(all(e["is_ai"] is False for e in log if e["author_id"] is None))

    def test_second_start_refused_while_running_then_allowed_after_abandon(self):
        self.assertTrue(session.start("owner", "Alice"))
        self.assertFalse(session.start("other", "Bob"))
        session.abandon()
        self.assertTrue(session.start("other", "Bob"))
        self.assertTrue(session.is_owner("other"))
        self.assertFalse(session.is_owner("owner"))


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0.2, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=5, DEBATE_DURATION_S=60,
                   IDLE_ABANDON_S=0.1)
class IdleAbandonTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()
        session.clients = 0

    def tearDown(self):
        session.abandon()
        session.clients = 0

    def test_game_abandoned_when_last_client_leaves(self):
        session.start("owner", "Alice")
        session.client_connected()
        session.client_disconnected()
        self.assertTrue(wait_until(lambda: not session.running, timeout=5))

    def test_reconnecting_within_grace_period_keeps_the_game(self):
        session.start("owner", "Alice")
        session.client_connected()
        session.client_disconnected()
        session.client_connected()
        time.sleep(0.4)
        self.assertTrue(session.running)

    def test_game_kept_while_another_client_is_connected(self):
        session.start("owner", "Alice")
        session.client_connected()
        session.client_connected()
        session.client_disconnected()
        time.sleep(0.4)
        self.assertTrue(session.running)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0.2, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=5, DEBATE_DURATION_S=60)
class AbandonTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_abandon_stops_the_game_immediately(self):
        session.start("owner", "Alice")
        self.assertTrue(session.running)
        session.abandon()
        self.assertFalse(session.running)
        self.assertIsNone(session.thinking)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5)
class AIStatsTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_stats_start_empty_in_the_snapshot(self):
        session.start("owner", "Alice")
        stats = session.snapshot()["ai_stats"]
        self.assertEqual(stats["total_tokens"], 0)
        self.assertEqual(stats["calls"], 0)

    def test_each_call_updates_the_model_and_cumulates_tokens(self):
        session.start("owner", "Alice")
        gen = session._gen
        session._record_ai_call(gen, "vendor/model-a", {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10})
        session._record_ai_call(gen, "vendor/model-b", {"prompt_tokens": 4, "completion_tokens": 1})
        stats = session.snapshot()["ai_stats"]
        self.assertEqual(stats, {"model": "vendor/model-b", "calls": 2, "total_tokens": 15})

    def test_calls_from_an_older_game_are_ignored(self):
        session.start("owner", "Alice")
        old_gen = session._gen
        session.start("owner", "Alice")
        session._record_ai_call(old_gen, "old", {"total_tokens": 99})
        self.assertEqual(session.snapshot()["ai_stats"]["total_tokens"], 0)

    def test_stats_update_live_at_night_too(self):
        # Badge de transparence pour l'humain, hors du jeu : il suit chaque appel,
        # nuit comprise (avant, il restait figé sur « en attente d'un appel »).
        session.start("owner", "Alice")
        gen = session._gen
        session.engine.state.phase = Phase.NUIT_LOUPS
        session._record_ai_call(gen, "nuit", {"total_tokens": 5})
        self.assertEqual(session.snapshot()["ai_stats"], {"model": "nuit", "calls": 1, "total_tokens": 5})


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5)
class AIBudgetTests(SimpleTestCase):
    """COUT-01 : le navigateur sait quand le budget de jetons de la partie est épuisé,
    pour afficher le bandeau et le badge « Limite IA atteinte »."""

    def setUp(self):
        session.abandon()
        session.reset()
        session.start("owner", "Moi")

    def tearDown(self):
        session.abandon()

    def test_budget_flag_is_false_in_a_new_game(self):
        self.assertIs(session.snapshot()["ai_budget_exhausted"], False)

    def _exhaust(self, cycle, phase):
        session.ai_health.budget_exhausted = True
        session.ai_health.budget_exhausted_at = (cycle, phase.value)

    def test_budget_flag_is_published_once_exhausted_by_day(self):
        session.engine.state.phase = Phase.JOUR_DEBAT
        self._exhaust(1, Phase.JOUR_DEBAT)
        self.assertIs(session.snapshot()["ai_budget_exhausted"], True)

    def test_a_new_game_starts_with_a_fresh_budget_flag(self):
        session.ai_health.budget_exhausted = True
        session.abandon()
        session.start("owner", "Moi")
        self.assertIs(session.snapshot()["ai_budget_exhausted"], False)

    def test_exhaustion_during_the_night_is_only_shown_at_daybreak(self):
        # Sinon l'apparition du badge révélerait qu'une IA a joué cette nuit.
        state = session.engine.state
        state.cycle, state.phase = 2, Phase.NUIT_SORCIERE
        self._exhaust(2, Phase.NUIT_SORCIERE)
        self.assertIs(session.snapshot()["ai_budget_exhausted"], False)
        state.phase = Phase.JOUR_DEBAT
        self.assertIs(session.snapshot()["ai_budget_exhausted"], True)
        state.cycle, state.phase = 3, Phase.NUIT_LOUPS  # une fois affiché, il reste affiché
        self.assertIs(session.snapshot()["ai_budget_exhausted"], True)

    def test_snapshot_has_no_side_effect_on_the_budget_flag(self):
        state = session.engine.state
        state.cycle, state.phase = 2, Phase.NUIT_LOUPS
        self._exhaust(2, Phase.NUIT_LOUPS)
        for _ in range(3):
            self.assertIs(session.snapshot()["ai_budget_exhausted"], False)

    def test_snapshot_exposes_the_debate_round(self):
        state = session.engine.state
        state.phase, state.debate_round, state.debate_max_rounds = Phase.JOUR_DEBAT, 2, 2
        snap = session.snapshot()
        self.assertEqual((snap["debate_round"], snap["debate_max_rounds"]), (2, 2))
        state.phase = Phase.JOUR_VOTE
        self.assertEqual(session.snapshot()["debate_round"], 0)
