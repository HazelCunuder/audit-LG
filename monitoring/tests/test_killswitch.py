"""COUT-04 : coupe-circuit des appels IA, relu à chaud."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from game.providers import AIHealth, FakeAIProvider, KillSwitchProvider
from monitoring import killswitch
from monitoring.models import AISwitch


class Recorder:
    def __init__(self):
        self.calls = 0

    def get_action(self, player_id, context):
        self.calls += 1
        return {"message": "vraie IA", "action": None}


class KillSwitchTests(TestCase):
    def setUp(self):
        killswitch.reset_cache()

    def tearDown(self):
        killswitch.reset_cache()

    def test_calls_are_allowed_by_default(self):
        self.assertTrue(killswitch.ai_calls_enabled())

    def test_switching_off_in_the_database_stops_real_calls(self):
        real = Recorder()
        provider = KillSwitchProvider(real, FakeAIProvider(delay_s=0), killswitch.ai_calls_enabled)
        context = {"alive_players": [{"id": "ia_1"}, {"id": "ia_2"}], "phase": "jour_debat", "legal_action_types": []}

        provider.get_action("ia_1", context)
        self.assertEqual(real.calls, 1)

        AISwitch.objects.create(ai_enabled=False)
        killswitch.reset_cache()
        for _ in range(3):
            provider.get_action("ia_1", context)
        self.assertEqual(real.calls, 1)  # plus aucun appel au fournisseur

    def test_value_is_cached_a_few_seconds_then_reread(self):
        clock = [100.0]
        now = lambda: clock[0]  # noqa: E731
        self.assertTrue(killswitch.ai_calls_enabled(now))
        AISwitch.objects.create(ai_enabled=False)
        clock[0] += 1
        self.assertTrue(killswitch.ai_calls_enabled(now))  # encore en cache
        clock[0] += killswitch.CACHE_S
        self.assertFalse(killswitch.ai_calls_enabled(now))

    def test_unreadable_database_keeps_calls_allowed(self):
        with mock.patch.object(AISwitch.objects, "filter", side_effect=RuntimeError("base injoignable")), \
                self.assertLogs("monitoring.killswitch", "ERROR"):
            self.assertTrue(killswitch.ai_calls_enabled())

    def test_admin_can_switch_off_and_it_takes_effect_immediately(self):
        admin = get_user_model().objects.create_superuser("boss", "", "Lune-rousse-1789!")
        self.client.force_login(admin)
        AISwitch.objects.create(ai_enabled=True)
        self.assertTrue(killswitch.ai_calls_enabled())
        response = self.client.post("/admin/monitoring/aiswitch/1/change/", {})  # case décochée
        self.assertEqual(response.status_code, 302)
        self.assertFalse(AISwitch.objects.get().ai_enabled)
        self.assertFalse(killswitch.ai_calls_enabled())
        self.assertEqual(self.client.get("/admin/monitoring/aiswitch/add/").status_code, 403)


class EnvironmentKillSwitchTests(TestCase):
    """QUAL-28 : la base gratuite expire ; le coupe-circuit doit rester
    utilisable sans elle, par une variable d'environnement."""

    def setUp(self):
        killswitch.reset_cache()

    def tearDown(self):
        killswitch.reset_cache()

    @override_settings(AI_CALLS_ENABLED=False)
    def test_environment_switch_cuts_calls_even_if_the_database_is_gone(self):
        with mock.patch.object(AISwitch.objects, "filter", side_effect=RuntimeError("base supprimée")):
            self.assertFalse(killswitch.ai_calls_enabled())

    @override_settings(AI_CALLS_ENABLED=False)
    def test_environment_switch_wins_over_the_admin_setting(self):
        AISwitch.objects.create(ai_enabled=True)
        self.assertFalse(killswitch.ai_calls_enabled())

    def test_calls_stay_allowed_by_default(self):
        from django.conf import settings
        self.assertTrue(settings.AI_CALLS_ENABLED)


class ScriptedNoticeTests(TestCase):
    """IA-03 : quand le coupe-circuit remplace les IA par l'IA scriptée,
    le joueur en est informé (indicateur publié dans l'état de la partie)."""

    CONTEXT = {"alive_players": [{"id": "ia_1"}, {"id": "ia_2"}], "phase": "jour_debat", "legal_action_types": []}

    def test_health_records_whether_the_ais_are_scripted(self):
        health, enabled = AIHealth(), [True]
        provider = KillSwitchProvider(Recorder(), FakeAIProvider(delay_s=0), lambda: enabled[0], health)
        provider.get_action("ia_1", self.CONTEXT)
        self.assertFalse(health.scripted)
        enabled[0] = False
        provider.get_action("ia_1", self.CONTEXT)
        self.assertTrue(health.scripted)
        enabled[0] = True  # appels rétablis : le bandeau disparaît
        provider.get_action("ia_1", self.CONTEXT)
        self.assertFalse(health.scripted)

    def test_only_scripted_answers_are_marked(self):
        enabled = [True]
        provider = KillSwitchProvider(Recorder(), FakeAIProvider(delay_s=0), lambda: enabled[0])
        self.assertNotIn("scripted", provider.get_action("ia_1", self.CONTEXT) or {})
        enabled[0] = False
        self.assertIs(provider.get_action("ia_1", self.CONTEXT)["scripted"], True)

    def test_snapshot_publishes_the_scripted_flag_and_the_page_has_the_banner(self):
        from django.test import Client, override_settings

        from game.session import session

        with override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30):
            session.abandon()
            session.reset()
            try:
                session.start("owner", "Moi")
                self.assertIs(session.snapshot()["ai_scripted"], False)
                session.ai_health.scripted = True
                self.assertIs(session.snapshot()["ai_scripted"], True)
            finally:
                session.abandon()
            client = Client()
            client.post("/nouvelle-partie/", {"pseudo": "Moi", "role": "loup"})
            try:
                self.assertContains(client.get("/jouer/"), "personnages scriptés")
            finally:
                session.abandon()

        from pathlib import Path

        from django.conf import settings as dj
        script = (Path(dj.BASE_DIR) / "game/static/game/play.js").read_text()
        self.assertIn("IA scriptée", script)  # badge à la place du nom du modèle
