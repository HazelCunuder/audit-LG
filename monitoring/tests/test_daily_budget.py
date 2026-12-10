"""COUT-06 : budget de jetons de tout le site sur 24 heures glissantes.

Les quotas gratuits des fournisseurs sont partagés par tous les joueurs : une
quinzaine de parties par jour les épuisaient, et les suivantes se jouaient avec
des IA muettes, sans explication.
"""

import logging
from datetime import timedelta
from unittest import mock

from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from agents.client import GROQ_FREE_DAILY_TOKENS, default_daily_token_budget
from tests.test_settings import run_settings
from game.session import session
from monitoring.daily_budget import DISPLAY_CACHE_S, daily_budget_reached, reset_cache, tokens_used_last_24h
from monitoring.models import Game, RoundCost

REAL_AI = dict(FAKE_AI=False, AI_DAILY_TOKEN_BUDGET=1_000)


def spend(tokens: int, hours_ago: float, game_id: str) -> None:
    game = Game.objects.create(game_id=game_id, started_at=timezone.now() - timedelta(hours=hours_ago))
    RoundCost.objects.create(game=game, round=1, calls=1, total_tokens=tokens // 2)
    RoundCost.objects.create(game=game, round=2, calls=1, total_tokens=tokens - tokens // 2)


class DailyBudgetTests(TestCase):
    def setUp(self):
        reset_cache()
        self.addCleanup(reset_cache)

    def test_only_games_started_in_the_last_24_hours_count(self):
        spend(300, hours_ago=1, game_id="recente")
        spend(200, hours_ago=23.5, game_id="hier-soir")
        spend(10_000, hours_ago=25, game_id="avant-hier")
        self.assertEqual(tokens_used_last_24h(), 500)

    def test_nothing_spent_means_zero(self):
        self.assertEqual(tokens_used_last_24h(), 0)

    @override_settings(**REAL_AI)
    def test_budget_is_reached_at_the_limit_not_before(self):
        spend(999, hours_ago=2, game_id="g1")
        self.assertFalse(daily_budget_reached())
        spend(1, hours_ago=1, game_id="g2")
        self.assertTrue(daily_budget_reached())

    @override_settings(**REAL_AI)
    def test_budget_frees_up_as_games_leave_the_window(self):
        spend(5_000, hours_ago=24.1, game_id="ancienne")
        self.assertFalse(daily_budget_reached())

    @override_settings(FAKE_AI=True, AI_DAILY_TOKEN_BUDGET=0)
    def test_scripted_ai_is_never_limited(self):
        self.assertFalse(daily_budget_reached())

    @override_settings(FAKE_AI=False, AI_DAILY_TOKEN_BUDGET=0)
    def test_zero_budget_means_no_new_game(self):
        self.assertTrue(daily_budget_reached())

    @override_settings(**REAL_AI)
    def test_unreadable_database_lets_games_start_and_is_logged(self):
        with mock.patch("monitoring.daily_budget.tokens_used_last_24h", side_effect=RuntimeError("base")), \
                self.assertLogs("monitoring.daily_budget", logging.ERROR) as logs:
            self.assertFalse(daily_budget_reached())
        self.assertIn("Budget quotidien d'IA illisible", logs.output[0])


    @override_settings(**REAL_AI)
    def test_home_display_rereads_the_database_at_most_every_30_seconds(self):
        clock = [1_000.0]
        self.assertFalse(daily_budget_reached(cached=True, now=lambda: clock[0]))
        spend(1_000, hours_ago=1, game_id="g1")
        with self.assertNumQueries(0):
            self.assertFalse(daily_budget_reached(cached=True, now=lambda: clock[0] + DISPLAY_CACHE_S - 1))
        clock[0] += DISPLAY_CACHE_S
        self.assertTrue(daily_budget_reached(cached=True, now=lambda: clock[0]))

    @override_settings(**REAL_AI)
    def test_starting_a_game_always_rereads_the_database(self):
        self.assertFalse(daily_budget_reached(cached=True))
        spend(1_000, hours_ago=1, game_id="g1")
        self.assertTrue(daily_budget_reached())

    @override_settings(**REAL_AI)
    def test_an_unreadable_database_is_logged_once_per_period_on_the_home_page(self):
        with mock.patch("monitoring.daily_budget.tokens_used_last_24h", side_effect=RuntimeError("base")), \
                self.assertLogs("monitoring.daily_budget", logging.ERROR) as logs:
            for _ in range(10):
                self.assertFalse(daily_budget_reached(cached=True))
        self.assertEqual(len(logs.output), 1)


class DefaultDailyBudgetTests(SimpleTestCase):
    def test_default_leaves_room_for_one_full_game_under_the_free_groq_quota(self):
        # 3 modèles Groq × 200 000 jetons par jour ; la dernière partie lancée sous le
        # seuil peut encore consommer un budget de partie complet.
        self.assertEqual(GROQ_FREE_DAILY_TOKENS, 600_000)
        self.assertEqual(default_daily_token_budget(150_000), 450_000)
        self.assertEqual(default_daily_token_budget(900_000), 0)

    def test_the_default_follows_the_configured_game_budget(self):
        code = "print(settings.AI_DAILY_TOKEN_BUDGET)"
        self.assertEqual(run_settings(code, DJANGO_DEBUG="1").stdout.strip(), "450000")
        self.assertEqual(run_settings(code, DJANGO_DEBUG="1", AI_TOKEN_BUDGET="300000").stdout.strip(), "300000")
        self.assertEqual(run_settings(code, DJANGO_DEBUG="1", AI_DAILY_TOKEN_BUDGET="1000000").stdout.strip(),
                         "1000000")


@override_settings(**REAL_AI)
class HomeWhenTheQuotaIsReachedTests(TestCase):
    def setUp(self):
        session.abandon()
        session.reset()
        reset_cache()
        self.addCleanup(reset_cache)
        spend(1_000, hours_ago=1, game_id="quota")

    def tearDown(self):
        session.abandon()

    def test_home_explains_and_offers_no_new_game(self):
        resp = Client().get("/")
        self.assertContains(resp, "Les IA du village se reposent")
        self.assertContains(resp, "quota du jour est atteint")
        self.assertNotContains(resp, "Commencer une partie")

    def test_new_game_is_refused_without_starting_anything(self):
        with self.assertLogs("game.views", logging.WARNING) as logs:
            resp = Client().post("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})
        self.assertIn("erreur=quota", resp["Location"])
        self.assertFalse(session.running)
        self.assertEqual(logs.output, [
            "WARNING:game.views:Budget quotidien d'IA atteint (limite 1000 jetons sur 24 h) : nouvelle partie refusée",
        ])

    @override_settings(AI_DAILY_TOKEN_BUDGET=1_000_000)
    def test_home_is_unchanged_under_the_budget(self):
        resp = Client().get("/")
        self.assertContains(resp, "Commencer une partie")
        self.assertNotContains(resp, "se reposent")


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5)
class OwnerKeepsTheirGameTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_the_home_page_uses_the_cached_reading(self):
        with mock.patch("game.views.daily_budget_reached", return_value=False) as check:
            Client().get("/")
        check.assert_called_once_with(cached=True)

    def test_the_player_can_still_resume_a_running_game(self):
        owner = Client()
        owner.post("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})
        with mock.patch("game.views.daily_budget_reached", return_value=True):
            resp = owner.get("/")
        self.assertContains(resp, "Les IA du village se reposent")
        self.assertContains(resp, "Reprendre ma partie")

    def test_a_late_refusal_is_explained(self):
        # Budget atteint entre l'affichage de l'accueil et le clic.
        self.assertContains(Client().get("/?erreur=quota"), "vient d'être atteint")
