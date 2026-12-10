"""Concurrence réelle sur la partie unique du serveur (QUAL-03).

Les autres tests enchaînent les actions une par une. Ici, plusieurs threads
agissent au même instant (threading.Barrier), comme plusieurs visiteurs, pour
vérifier que le verrou de la session tient : un seul propriétaire, jamais
d'état incohérent, et pas de threads qui s'accumulent d'une partie à l'autre.
"""
import threading
import time

from django.test import Client, SimpleTestCase, override_settings

from game.session import session, start_limiter

FAST = dict(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5)
WOLF = {"pseudo": "Alice", "role": "loup"}  # sollicitée dès la nuit 1 : la partie l'attend
ROUNDS = 15
VISITORS = 8


def _together(actions):
    """Lance toutes les actions au même instant et renvoie leurs résultats, dans l'ordre."""
    barrier = threading.Barrier(len(actions))
    results = [None] * len(actions)
    errors = []

    def run(i, action):
        try:
            barrier.wait()
            results[i] = action()
        except Exception as exc:  # pragma: no cover - remonté par l'assertion ci-dessous
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i, a)) for i, a in enumerate(actions)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not errors, errors
    return results


@override_settings(**FAST)
class SimultaneousStartTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()
        start_limiter.clear()

    def tearDown(self):
        session.abandon()

    def test_visitors_starting_at_the_same_time_get_a_single_owner(self):
        for round_ in range(ROUNDS):
            clients = [Client() for _ in range(VISITORS)]
            answers = _together([lambda c=c: c.post("/nouvelle-partie/", WOLF) for c in clients])
            winners = [c for c, r in zip(clients, answers, strict=True) if r["Location"] == "/jouer/"]
            self.assertEqual(len(winners), 1, f"tour {round_} : {[r['Location'] for r in answers]}")
            # Le gagnant est bien le propriétaire : lui seul ouvre la page de jeu.
            self.assertEqual(winners[0].get("/jouer/").status_code, 200)
            for c in clients:
                if c is not winners[0]:
                    self.assertEqual(c.get("/jouer/")["Location"], "/")
            session.abandon()

    def test_session_start_is_atomic(self):
        for round_ in range(ROUNDS):
            owners = [f"joueur-{i}" for i in range(VISITORS)]
            started = _together([lambda o=o: session.start(o, "Alice") for o in owners])
            self.assertEqual(sum(started), 1, f"tour {round_}")
            self.assertEqual(session.owner, owners[started.index(True)])
            self.assertTrue(session.running)
            session.abandon()

    def test_abandon_racing_a_new_start_leaves_a_consistent_state(self):
        for round_ in range(ROUNDS):
            self.assertTrue(session.start("ancien", "Alice"))
            _, started = _together([session.abandon, lambda: session.start("nouveau", "Bob")])
            if started and session.running:
                # La nouvelle partie a gagné la course : elle est entière et à son propriétaire.
                self.assertEqual(session.owner, "nouveau")
                self.assertEqual(session.snapshot()["me"]["pseudo"], "Bob")
            else:
                # Sinon, plus rien ne tourne et aucun ancien propriétaire ne garde la main.
                self.assertFalse(session.running, f"tour {round_}")
                self.assertNotEqual(session.owner, "ancien")
            session.abandon()


@override_settings(**FAST, IDLE_ABANDON_S=30, GAME_RETENTION_S=600)
class ThreadLeakTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def _settle(self, baseline, timeout=5.0):
        end = time.monotonic() + timeout
        while threading.active_count() > baseline and time.monotonic() < end:
            time.sleep(0.05)
        return threading.active_count()

    def test_repeated_games_do_not_pile_up_threads(self):
        baseline = threading.active_count()
        for _ in range(60):
            self.assertTrue(session.start("joueur", "Alice"))
            time.sleep(0.01)  # le temps que la boucle de jeu démarre et attende le joueur
            session.abandon()
        leftover = self._settle(baseline)
        names = sorted(t.name for t in threading.enumerate())
        self.assertLessEqual(leftover, baseline, f"threads restants : {names}")

    def test_owner_restarting_in_a_loop_does_not_pile_up_threads(self):
        baseline = threading.active_count()
        for _ in range(60):
            self.assertTrue(session.start("joueur", "Alice"))  # relance sans abandon préalable
            time.sleep(0.01)
        session.abandon()
        leftover = self._settle(baseline)
        names = sorted(t.name for t in threading.enumerate())
        self.assertLessEqual(leftover, baseline, f"threads restants : {names}")
