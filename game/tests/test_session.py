import time
from unittest.mock import patch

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

    # Sans l'abandon pour inactivité (SEC-02), qui arrêterait cette partie au 3e délai dépassé :
    # ce test vérifie que le moteur ne bloque jamais, même sans aucune réponse humaine.
    @override_settings(MAX_HUMAN_TIMEOUTS=0)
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

    def test_clients_of_a_previous_game_do_not_count_for_the_new_one(self):
        """SEC-01 : un onglet de l'ancienne partie ne maintient pas la nouvelle en vie,
        et sa déconnexion ne la fait pas abandonner."""
        session.start("alice", "Alice")
        old_game = session.game_id
        session.client_connected(old_game)
        session.abandon()
        session.start("bob", "Bob")
        self.assertNotEqual(session.game_id, old_game)
        self.assertEqual(session.clients, 0)

        session.client_connected(session.game_id)
        session.client_disconnected(old_game)  # l'onglet d'Alice se ferme
        time.sleep(0.4)
        self.assertTrue(session.running)
        self.assertEqual(session.clients, 1)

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
        session.engine.state.phase = Phase.JOUR_DEBAT  # la nuit, le compteur est figé (FON-01)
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

    def test_call_overtaken_by_a_new_game_is_not_counted_in_it(self):
        """QUAL-29 : la partie change pendant l'enregistrement d'un appel de l'ancienne."""
        from unittest import mock

        import game.session as module

        session.start("owner", "Alice")
        old_gen, add_call = session._gen, module._add_call

        def restart_then_add(*args):  # nouvelle partie juste après le contrôle de l'ancienne
            if session._gen is old_gen:
                session.start("owner", "Alice", Role.LOUP)
            return add_call(*args)

        with mock.patch.object(module, "_add_call", restart_then_add):
            session._record_ai_call(old_gen, "ancien", {"total_tokens": 99})
        self.assertIsNot(session._gen, old_gen)
        empty = {"model": None, "calls": 0, "total_tokens": 0}
        self.assertEqual((session.ai_stats, session._day_ai_stats), (empty, empty))

    def test_game_cannot_change_while_a_call_is_being_counted(self):
        """QUAL-29 : les compteurs et le changement de partie partagent le même verrou."""
        import threading

        session.start("owner", "Alice", Role.LOUP)
        old_gen = session._gen
        change = threading.Thread(target=session.abandon)
        with session._stats_lock:
            change.start()
            change.join(0.2)
            self.assertIs(session._gen, old_gen)
        change.join(5)
        self.assertIsNot(session._gen, old_gen)

    def test_stats_frozen_at_night(self):
        # FON-01 : la nuit, seuls les loups IA et la sorcière IA sont appelés. Le compteur
        # ne doit pas bouger, sinon il révèle si la sorcière vit et ses potions restantes.
        session.start("owner", "Alice")
        gen = session._gen
        session.engine.state.phase = Phase.JOUR_DEBAT
        session._record_ai_call(gen, "jour", {"total_tokens": 10})
        for phase in (Phase.NUIT_LOUPS, Phase.NUIT_SORCIERE):
            session.engine.state.phase = phase
            session._record_ai_call(gen, "nuit", {"total_tokens": 5})
            self.assertEqual(session.snapshot()["ai_stats"], {"model": "jour", "calls": 1, "total_tokens": 10})

    def test_night_calls_not_revealed_at_dawn(self):
        # Publier le cumul au lever du jour trahirait aussi le nombre d'appels de la nuit.
        session.start("owner", "Alice")
        gen = session._gen
        session.engine.state.phase = Phase.NUIT_SORCIERE
        session._record_ai_call(gen, "nuit", {"total_tokens": 5})
        session._record_ai_call(gen, "nuit", {"total_tokens": 5})
        session.engine.state.phase = Phase.JOUR_DEBAT
        self.assertEqual(session.snapshot()["ai_stats"]["calls"], 0)
        session._record_ai_call(gen, "jour", {"total_tokens": 10})
        self.assertEqual(session.snapshot()["ai_stats"], {"model": "jour", "calls": 1, "total_tokens": 10})

    def test_full_total_shown_once_the_game_is_over(self):
        session.start("owner", "Alice")
        gen = session._gen
        session.engine.state.phase = Phase.NUIT_LOUPS
        session._record_ai_call(gen, "nuit", {"total_tokens": 5})
        session.engine.state.phase = Phase.JOUR_VOTE
        session._record_ai_call(gen, "jour", {"total_tokens": 10})
        session.engine.state.phase = Phase.TERMINEE
        self.assertEqual(session.snapshot()["ai_stats"], {"model": "jour", "calls": 2, "total_tokens": 15})


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0.2, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=5, DEBATE_DURATION_S=60,
                   IDLE_ABANDON_S=0.1)
class GhostGameTests(SimpleTestCase):
    """SEC-02 : une partie lancée sans navigateur, ou laissée à l'abandon, ne tourne pas indéfiniment."""

    def setUp(self):
        session.abandon()
        session.reset()
        session.clients = 0

    def tearDown(self):
        session.abandon()
        session.clients = 0

    def test_game_without_any_client_is_abandoned(self):
        session.start("owner", "Alice")
        self.assertIsNotNone(session._idle_timer)
        self.assertTrue(wait_until(lambda: not session.running, timeout=5))

    def test_client_connecting_in_time_keeps_the_game(self):
        session.start("owner", "Alice")
        session.client_connected(session.game_id)
        time.sleep(0.4)
        self.assertTrue(session.running)

    @override_settings(MAX_GAME_DURATION_S=0.3, IDLE_ABANDON_S=30)
    def test_game_is_abandoned_after_its_maximum_duration(self):
        session.start("owner", "Alice")
        session.client_connected(session.game_id)
        self.assertTrue(session.running)
        self.assertTrue(wait_until(lambda: not session.running, timeout=5))

    @override_settings(MAX_GAME_DURATION_S=0.3, IDLE_ABANDON_S=30)
    def test_maximum_duration_timer_of_an_old_game_does_not_stop_the_new_one(self):
        session.start("owner", "Alice")
        with self.settings(MAX_GAME_DURATION_S=60):
            session.start("owner", "Alice")
        session.client_connected(session.game_id)
        time.sleep(0.6)
        self.assertTrue(session.running)

    @override_settings(FAKE_AI_DELAY_S=0, HUMAN_TIMEOUT_S=0.05, IDLE_ABANDON_S=30, MAX_HUMAN_TIMEOUTS=3)
    def test_game_is_abandoned_after_consecutive_human_timeouts(self):
        session.start("owner", "Alice", Role.LOUP)  # le loup humain est sollicité dès la 1re nuit
        session.client_connected(session.game_id)
        human = session.human  # effacé de la session à l'abandon (RGPD-04)
        self.assertTrue(wait_until(lambda: not session.running, timeout=10))
        self.assertFalse(session.finished)  # arrêtée pour inactivité, pas arrivée au bout
        self.assertGreaterEqual(human.consecutive_timeouts, 3)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5,
                   MAX_HUMAN_TIMEOUTS=0, IDLE_ABANDON_S=30)
class RetentionTests(SimpleTestCase):
    """RGPD-04 : les données d'une partie ne restent pas en mémoire sans limite."""

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def _write_personal_data(self):
        session.engine.state.main_room_log.append({"author": "human", "text": "J'habite rue des Lilas"})

    def _assert_purged(self):
        # Il ne reste qu'une copie anonymisée et inerte : aucune donnée personnelle.
        self.assertTrue(session.purged)
        self.assertFalse(session.active)
        state = session.engine.state
        self.assertEqual(state.players["human"].pseudo, "")
        self.assertEqual(state.main_room_log, [])
        self.assertEqual(state.wolf_room_log, [])
        self.assertNotIn("Lilas", repr(state))
        self.assertNotIn("Camille", repr(state))
        self.assertIsNone(session.human)
        self.assertIsNone(session.owner)
        self.assertFalse(session.is_owner("owner"))
        self.assertEqual(session.snapshot(), {"active": False})

    def test_abandon_erases_the_game_immediately(self):
        session.start("owner", "Camille Durand")
        self._write_personal_data()
        session.abandon()
        self._assert_purged()

    @override_settings(IDLE_ABANDON_S=0.1)
    def test_automatic_abandon_erases_the_game(self):
        session.start("owner", "Camille Durand")
        self._write_personal_data()
        self.assertTrue(wait_until(lambda: session.purged, timeout=5))
        self._assert_purged()

    @override_settings(GAME_RETENTION_S=0.3)
    def test_finished_game_is_kept_for_the_end_screen_then_erased(self):
        session.start("owner", "Camille Durand")
        self.assertTrue(wait_until(lambda: session.finished and not session.running))
        self.assertTrue(session.is_owner("owner"))  # écran de fin encore disponible
        self.assertTrue(wait_until(lambda: session.purged, timeout=5))
        self._assert_purged()

    @override_settings(GAME_RETENTION_S=0.3)
    def test_retention_timer_of_an_old_game_does_not_erase_the_new_one(self):
        session.start("owner", "Camille Durand")
        self.assertTrue(wait_until(lambda: session.finished and not session.running))
        with self.settings(HUMAN_TIMEOUT_S=30):
            session.start("owner", "Camille Durand", Role.LOUP)
        time.sleep(0.6)
        self.assertIsNotNone(session.engine)
        self.assertTrue(session.running)

    def test_game_thread_writing_after_the_purge_does_not_restore_data(self):
        session.start("owner", "Camille Durand")
        original = session.engine.state
        session.abandon()
        original.main_room_log.append({"author": "human", "text": "écrit après la purge"})
        self.assertEqual(session.engine.state.main_room_log, [])

    def test_new_game_after_a_purge_is_active(self):
        session.start("owner", "Camille Durand")
        session.abandon()
        session.start("owner", "Alice")
        self.assertFalse(session.purged)
        self.assertTrue(session.active)
        self.assertEqual(session.snapshot()["me"]["pseudo"], "Alice")

    def test_late_ai_call_of_an_abandoned_game_is_ignored(self):
        session.start("owner", "Alice")
        gen = session._gen
        session.abandon()
        session._record_ai_call(gen, "tardif", {"total_tokens": 5})
        self.assertEqual(session.ai_stats["calls"], 0)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=5, DEBATE_DURATION_S=5,
                   IDLE_ABANDON_S=30)
class LoggingTests(SimpleTestCase):
    """QUAL-01 : erreurs et abandons sont journalisés, sans données personnelles."""

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_crash_of_the_game_loop_is_logged_and_shown_to_the_player(self):
        from unittest import mock

        from engine.engine import GameEngine
        from game.session import INTERRUPTED_TEXT

        with mock.patch.object(GameEngine, "run_night_cycle", side_effect=RuntimeError("bug simulé")), \
                self.assertLogs("game.session", "ERROR") as logs:
            session.start("owner", "Camille Durand")
            game_id = session.game_id
            self.assertTrue(wait_until(lambda: not session.running, timeout=5))
        self.assertTrue(session.interrupted)
        snap = session.snapshot()
        self.assertTrue(snap["interrupted"])
        self.assertEqual(snap["main_log"][-1]["text"], INTERRUPTED_TEXT)
        output = "\n".join(logs.output)
        self.assertIn(game_id, output)
        self.assertIn("RuntimeError: bug simulé", output)  # trace complète pour le diagnostic
        self.assertNotIn("Camille", output)

    def test_late_crash_is_logged_with_the_id_of_its_own_game(self):
        """QUAL-29 : l'erreur d'une ancienne partie ne doit pas accuser la nouvelle."""
        import threading
        from unittest import mock

        from engine.engine import GameEngine

        entered, crash = threading.Event(), threading.Event()
        self.addCleanup(crash.set)

        def blocked_then_crash(*args, **kwargs):
            entered.set()
            crash.wait(5)
            raise RuntimeError("bug simulé")

        with self.assertLogs("game.session", "ERROR") as logs:
            with mock.patch.object(GameEngine, "run_night_cycle", side_effect=blocked_then_crash):
                session.start("owner", "Alice")
                self.assertTrue(entered.wait(5))
            old_id = session.game_id
            session.start("owner", "Alice", Role.LOUP)
            new_id = session.game_id
            crash.set()
            self.assertTrue(wait_until(lambda: logs.output, timeout=5))
        output = "\n".join(logs.output)
        self.assertIn(old_id, output)
        self.assertNotIn(new_id, output)
        self.assertFalse(session.interrupted)  # la nouvelle partie n'est pas touchée

    def test_normal_game_is_not_marked_interrupted(self):
        session.start("owner", "Alice")
        self.assertFalse(session.snapshot()["interrupted"])

    def test_abandon_is_logged_with_its_reason_and_no_personal_data(self):
        # Loup : sollicité dès la première nuit, avant toute mort, la partie l'attend forcément.
        # Avec un rôle tiré au sort, il pouvait mourir et la partie finir avant l'abandon (QUAL-20).
        session.start("owner", "Camille Durand", Role.LOUP)
        game_id = session.game_id
        with self.assertLogs("game.session", "INFO") as logs:
            session.abandon()
        self.assertEqual(logs.output, [f"INFO:game.session:Partie {game_id} abandonnée : abandon par le joueur"])

    @override_settings(IDLE_ABANDON_S=0.1)
    def test_automatic_abandon_reason_is_logged(self):
        # Loup : même raison que le test précédent.
        with self.assertLogs("game.session", "INFO") as logs:
            session.start("owner", "Alice", Role.LOUP)
            self.assertTrue(wait_until(lambda: not session.running, timeout=5))
        self.assertTrue(any("aucun client connecté" in line for line in logs.output))


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=1.5,
                   IDLE_ABANDON_S=60, MAX_HUMAN_TIMEOUTS=0)
class DebateDurationTests(SimpleTestCase):
    """FON-04 : un humain qui ne répond pas ne prolonge pas le débat (délai humain 30 s, débat 1,5 s)."""

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_debate_ends_on_time_even_if_the_human_does_not_answer(self):
        for _ in range(10):  # l'humain doit être vivant au débat (il peut être dévoré la 1re nuit)
            session.start("owner", "Alice", Role.VILLAGEOIS)
            self.assertTrue(wait_until(lambda: session.engine.state.phase == Phase.JOUR_DEBAT, timeout=5))
            if session.engine.state.players["human"].alive:
                break
            session.abandon()
        else:
            self.skipTest("humain dévoré à chaque tirage")
        start = time.monotonic()
        self.assertTrue(wait_until(lambda: session.engine.state.phase != Phase.JOUR_DEBAT, timeout=10))
        self.assertLess(time.monotonic() - start, 3)  # avant correction : 30 s (délai humain complet)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5,
                   IDLE_ABANDON_S=60)
class EventDrivenBroadcastTests(SimpleTestCase):
    """QUAL-18 : l'état est diffusé sur changement, pas reconstruit toutes les 250 ms."""

    def setUp(self):
        session.abandon()
        session.reset()
        self.publishes = []
        session.publish = lambda: self.publishes.append(time.monotonic())  # compte les diffusions du thread

    def tearDown(self):
        del session.publish
        session.abandon()

    def _start_waiting_for_the_human(self):
        session.start("owner", "Alice", Role.LOUP)  # le loup humain est sollicité dès la 1re nuit
        self.assertTrue(wait_until(lambda: session.human and session.human.pending, timeout=5))
        time.sleep(0.3)

    def test_no_rebuild_storm_while_nothing_changes(self):
        self._start_waiting_for_the_human()
        before = len(self.publishes)
        time.sleep(2)
        self.assertLessEqual(len(self.publishes) - before, 3)  # avant : 8 (toutes les 250 ms)

    def test_a_signalled_change_is_broadcast_quickly(self):
        self._start_waiting_for_the_human()
        before = len(self.publishes)
        t0 = time.monotonic()
        session._notify()
        self.assertTrue(wait_until(lambda: len(self.publishes) > before, timeout=2))
        self.assertLess(self.publishes[before] - t0, 0.3)

    def test_burst_of_changes_is_grouped(self):
        self._start_waiting_for_the_human()
        before = len(self.publishes)
        for _ in range(20):
            session._notify()
        time.sleep(0.5)
        self.assertLessEqual(len(self.publishes) - before, 3)

    def test_broadcast_thread_stops_with_the_game(self):
        self._start_waiting_for_the_human()
        session.abandon()
        time.sleep(0.3)
        self.assertFalse([t for t in __import__("threading").enumerate()
                          if t.name == "game-watch" and t.is_alive()])


class EndTitleTests(SimpleTestCase):
    """FON-15 a : le titre de fin est accordé au camp gagnant."""

    def test_end_title_agrees_with_the_winning_camp(self):
        from engine.models import Camp
        from game.session import WINNER_TITLES

        self.assertEqual(WINNER_TITLES[Camp.VILLAGEOIS], "Le Village gagne !")
        self.assertEqual(WINNER_TITLES[Camp.LOUPS], "Les Loups-Garous gagnent !")

    @override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5)
    def test_snapshot_sends_the_title_and_the_page_shows_it_as_is(self):
        from pathlib import Path

        from engine.models import Camp

        session.abandon()
        session.reset()
        session.start("owner", "Moi")
        try:
            session.engine.state.winner = Camp.VILLAGEOIS
            self.assertEqual(session.snapshot()["winner_title"], "Le Village gagne !")
        finally:
            session.abandon()
        play_js = (Path(__file__).resolve().parents[1] / "static" / "game" / "play.js").read_text()
        self.assertIn("s.winner_title", play_js)
        self.assertNotIn('" gagnent !"', play_js)


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=0.05, DEBATE_DURATION_S=5)
class NightSecrecyTests(SimpleTestCase):
    """FON-11 : la nuit ne trahit pas l'activité de la sorcière IA."""

    def setUp(self):
        session.abandon()
        session.reset()
        session.start("owner", "Moi")

    def tearDown(self):
        session.abandon()

    def test_ai_down_banner_is_frozen_during_the_night(self):
        state = session.engine.state
        state.cycle, state.phase = 2, Phase.JOUR_VOTE
        self.assertIs(session.snapshot()["ai_down"], False)
        state.phase = Phase.NUIT_SORCIERE
        session.ai_health.consecutive_failures = 5  # la sorcière IA vient d'échouer
        self.assertIs(session.snapshot()["ai_down"], False)
        state.phase = Phase.JOUR_DEBAT
        self.assertIs(session.snapshot()["ai_down"], True)
        state.cycle, state.phase = 3, Phase.NUIT_LOUPS  # montré de jour : il le reste la nuit
        session.ai_health.consecutive_failures = 0
        self.assertIs(session.snapshot()["ai_down"], True)

    def test_a_new_game_starts_with_the_banner_off(self):
        session.engine.state.phase = Phase.JOUR_DEBAT
        session.ai_health.consecutive_failures = 5
        session.snapshot()
        session.abandon()
        session.start("owner", "Moi")
        session.engine.state.phase = Phase.NUIT_LOUPS
        self.assertIs(session.snapshot()["ai_down"], False)

    @override_settings(WITCH_PHASE_S=7.5)
    def test_engine_gets_the_witch_phase_duration_and_the_stop_event(self):
        session.abandon()
        session.start("owner", "Moi")
        self.assertEqual(session.engine.witch_phase_s, 7.5)
        session._stop.set()  # comme un abandon : l'attente doit rendre la main aussitôt
        with patch.object(session, "_notify") as notify:
            started = time.monotonic()
            session.engine.wait(30)
        self.assertLess(time.monotonic() - started, 5)
        notify.assert_called()  # la phase s'affiche même si la sorcière n'est pas appelée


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


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=5, DEBATE_DURATION_S=5,
                   IDLE_ABANDON_S=30)
class SingleGameLoopTests(SimpleTestCase):
    """QUAL-05 : le serveur joue la partie avec la boucle du moteur (GameEngine.play),
    la même que celle des tests ; il n'y ajoute que ses points d'accroche."""

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_the_server_uses_the_engine_loop(self):
        from unittest import mock

        from engine.engine import GameEngine
        from game.session import _SessionLoopHooks

        calls = []
        real_play = GameEngine.play

        def spy(engine, provider, *args, **kwargs):
            calls.append(kwargs.get("hooks"))
            return real_play(engine, provider, *args, **kwargs)

        with mock.patch.object(GameEngine, "play", spy):
            session.start("owner", "Alice")
            self.assertTrue(wait_until(lambda: calls, timeout=5))
        self.assertIsInstance(calls[0], _SessionLoopHooks)

    def test_hooks_drive_the_debate_clock_and_the_stop(self):
        import threading

        from game.session import NIGHT_FALLS_TEXT, _SessionLoopHooks

        session.start("owner", "Alice")
        session.abandon()  # la vraie boucle s'arrête : on pilote les points d'accroche à la main
        session.reset()
        session.start("owner", "Alice")
        engine, stop = session.engine, threading.Event()
        said = []
        hooks = _SessionLoopHooks(session, session._gen, engine, stop, said.append)

        hooks.night_falls()
        self.assertEqual(said, [NIGHT_FALLS_TEXT])
        is_time_up = hooks.day_starts()
        self.assertIsNotNone(session.debate_deadline)  # le chrono du débat est affiché
        self.assertFalse(is_time_up())
        self.assertFalse(hooks.should_stop())
        stop.set()  # abandon : le débat et la partie s'arrêtent
        self.assertTrue(is_time_up())
        self.assertTrue(hooks.should_stop())
        hooks.day_ended(None, [], None)
        self.assertIsNone(session.debate_deadline)

    def test_reset_keeps_what_belongs_to_the_server(self):
        # Ces attributs étaient conservés par getattr ; ils sont maintenant créés une
        # seule fois dans __init__, et reset() n'y touche plus.
        saved = session.loop, session.clients
        sentinel_loop = object()
        session.loop, session.clients = sentinel_loop, 2
        try:
            session.reset()
            self.assertIs(session.loop, sentinel_loop)
            self.assertEqual(session.clients, 2)
        finally:
            session.loop, session.clients = saved

    def test_a_fresh_session_has_no_server_state(self):
        from game.session import GameSession

        fresh = GameSession()
        self.assertIsNone(fresh.loop)
        self.assertEqual(fresh.clients, 0)
        self.assertIsNone(fresh._idle_timer)
        self.assertIsNone(fresh._max_timer)
        self.assertIsNone(fresh._purge_timer)
