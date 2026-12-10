import os
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

from monitoring.models import Game, RoundCost


class CostAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "", "mdp")
        game = Game.objects.create(game_id="partie-1", started_at="2026-11-05T12:00:00Z")
        RoundCost.objects.create(game=game, round=1, calls=2, prompt_tokens=100,
                                 completion_tokens=20, total_tokens=120)
        RoundCost.objects.create(game=game, round=2, calls=1, prompt_tokens=10,
                                 completion_tokens=1, total_tokens=11)
        self.game = game

    def test_admin_requires_login(self):
        response = self.client.get("/admin/monitoring/game/")
        self.assertEqual(response.status_code, 302)

    def test_game_list_shows_totals_across_rounds(self):
        self.client.force_login(self.admin)
        response = self.client.get("/admin/monitoring/game/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "partie-1")
        self.assertContains(response, "131")  # 120 + 11 jetons

    def test_game_detail_and_round_list_are_viewable_but_read_only(self):
        self.client.force_login(self.admin)
        detail = self.client.get(f"/admin/monitoring/game/{self.game.pk}/change/")
        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, 'name="_save"')
        self.assertEqual(self.client.get("/admin/monitoring/roundcost/").status_code, 200)
        self.assertEqual(self.client.get("/admin/monitoring/game/add/").status_code, 403)


class EnsureAdminCommandTests(TestCase):
    def _run(self, env):
        with mock.patch.dict(os.environ, env, clear=False):
            call_command("ensure_admin", stdout=StringIO())

    def test_creates_the_superuser_once(self):
        env = {"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": "Lune-rousse-1789!"}
        self._run(env)
        self._run(env)  # deuxième build : rien ne change
        user = get_user_model().objects.get(username="boss")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.check_password("Lune-rousse-1789!"))

    def test_weak_password_fails_the_build(self):
        # SEC-05 : « 1 » était accepté ; le build doit maintenant échouer sans créer le compte.
        for weak in ("1", "secret", "password1234", "123456789012"):
            with self.subTest(weak=weak), self.assertRaises(CommandError):
                self._run({"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": weak})
        self.assertFalse(get_user_model().objects.exists())

    def test_existing_account_with_a_weak_configured_password_fails_the_build(self):
        # SEC-17 : le compte existait avant SEC-05 ; le build passait sans rien vérifier.
        get_user_model().objects.create_superuser("boss", "", "1")
        with self.assertRaises(CommandError):
            self._run({"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": "1"})

    def test_existing_account_is_aligned_on_the_configured_password(self):
        # SEC-17 : l'ancien mot de passe faible ne doit plus ouvrir l'admin.
        get_user_model().objects.create_superuser("boss", "", "1")
        self._run({"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_PASSWORD": "Lune-rousse-1789!"})
        user = get_user_model().objects.get(username="boss")
        self.assertFalse(user.check_password("1"))
        self.assertTrue(user.check_password("Lune-rousse-1789!"))
        self.assertTrue(user.is_superuser)

    def test_obvious_username_fails_the_build(self):
        # SEC-16 : le blocage se fait par identifiant ; « admin » permettait à
        # n'importe qui de bloquer l'exploitant pendant 1 h.
        for name in ("admin", "Admin", " root "):
            with self.subTest(name=name), self.assertRaises(CommandError):
                self._run({"DJANGO_SUPERUSER_USERNAME": name, "DJANGO_SUPERUSER_PASSWORD": "Lune-rousse-1789!"})
        self.assertFalse(get_user_model().objects.exists())

    def test_does_nothing_without_credentials(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            call_command("ensure_admin", stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())


class AdminLoginLockoutTests(TestCase):
    """SEC-05 : 5 échecs bloquent le compte, même avec le bon mot de passe ensuite."""

    def test_account_is_locked_after_five_failures(self):
        get_user_model().objects.create_superuser("boss", "", "Lune-rousse-1789!")
        for i in range(5):
            self.client.post("/admin/login/", {"username": "boss", "password": f"essai{i}"})
        response = self.client.post("/admin/login/", {"username": "boss", "password": "Lune-rousse-1789!"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.client.get("/admin/").status_code, 302)  # toujours pas connecté

    def test_a_few_failures_then_success_is_allowed(self):
        get_user_model().objects.create_superuser("boss", "", "Lune-rousse-1789!")
        for i in range(3):
            self.client.post("/admin/login/", {"username": "boss", "password": f"essai{i}"})
        self.client.post("/admin/login/", {"username": "boss", "password": "Lune-rousse-1789!"})
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_no_ip_address_is_written_to_the_database(self):
        # RGPD-01 : la page de confidentialité annonce que l'adresse IP n'est jamais
        # écrite sur disque ; axes l'enregistrait pour chaque tentative de connexion.
        from axes.models import AccessAttempt, AccessLog

        get_user_model().objects.create_superuser("boss", "", "Lune-rousse-1789!")
        self.client.post("/admin/login/", {"username": "boss", "password": "essai"},
                         REMOTE_ADDR="203.0.113.7")
        self.client.post("/admin/login/", {"username": "boss", "password": "Lune-rousse-1789!"},
                         REMOTE_ADDR="203.0.113.7")
        self.assertFalse(AccessAttempt.objects.exclude(ip_address=None).exists())
        self.assertFalse(AccessLog.objects.exists())
        self.assertNotIn("203.0.113.7", repr(list(AccessAttempt.objects.values())))
