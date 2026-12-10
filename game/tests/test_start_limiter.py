"""RGPD-06 : l'adresse IP est oubliée au bout d'une heure, et la limite de parties
par adresse (SEC-02) tient même quand plusieurs lancements arrivent en même temps."""
import threading
import time
from unittest import mock

from django.test import Client, SimpleTestCase, override_settings

from game.session import START_WINDOW_S, StartLimiter, session, start_limiter

ALICE, BOB = "203.0.113.7", "198.51.100.9"


class ForgetAddressTests(SimpleTestCase):
    def setUp(self):
        self.now = 1000.0
        patcher = mock.patch("game.session.time.monotonic", lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.limiter = StartLimiter()
        self.addCleanup(self.limiter.clear)

    def test_the_visit_of_someone_else_erases_an_expired_address(self):
        self.limiter.reserve(ALICE, 3)
        self.now += START_WINDOW_S
        self.limiter.reserve(BOB, 3)
        self.assertEqual(list(self.limiter._starts), [BOB])

    def test_an_address_is_kept_and_counted_until_the_end_of_the_hour(self):
        for _ in range(3):
            self.assertTrue(self.limiter.reserve(ALICE, 3))
        self.now += START_WINDOW_S - 1
        self.assertFalse(self.limiter.reserve(ALICE, 3))
        self.now += 1
        self.assertTrue(self.limiter.reserve(ALICE, 3))

    def test_the_timer_targets_the_oldest_start(self):
        self.limiter.reserve(ALICE, 3)
        self.assertEqual(self.limiter._timer.interval, START_WINDOW_S)

    def test_without_a_limit_no_address_is_kept(self):
        self.assertTrue(self.limiter.reserve(ALICE, 0))
        self.assertEqual(self.limiter._starts, {})


class ForgetAddressWithoutVisitTests(SimpleTestCase):
    """Vrai minuteur, fenêtre courte : personne ne revient sur le site."""

    def test_every_address_is_erased_without_any_new_visit(self):
        limiter = StartLimiter(window_s=0.3)
        self.addCleanup(limiter.clear)
        limiter.reserve(ALICE, 3)
        time.sleep(0.15)
        limiter.reserve(BOB, 3)  # expire plus tard : le minuteur doit se réarmer
        end = time.monotonic() + 5
        while limiter._starts and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual(limiter._starts, {})


@override_settings(FAKE_AI=True, MAX_GAMES_PER_IP_PER_HOUR=3)
class SimultaneousStartsTests(SimpleTestCase):
    def setUp(self):
        start_limiter.clear()
        self.addCleanup(start_limiter.clear)

    def _post(self):
        return Client(REMOTE_ADDR=ALICE).post("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})

    def test_simultaneous_starts_cannot_exceed_the_limit(self):
        def slow_start(*args):
            time.sleep(0.2)  # laisse arriver toutes les requêtes avant la fin du premier lancement
            return True

        answers = []
        with mock.patch.object(session, "start", side_effect=slow_start):
            threads = [threading.Thread(target=lambda: answers.append(self._post()["Location"])) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(sorted(answers), ["/?erreur=limite"] * 5 + ["/jouer/"] * 3)

    def test_a_start_that_crashes_is_not_counted(self):
        with mock.patch.object(session, "start", side_effect=RuntimeError("bug simulé")), \
                self.assertRaises(RuntimeError):
            self._post()
        self.assertEqual(start_limiter._starts, {})
