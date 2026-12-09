import time

from channels.testing import WebsocketCommunicator
from django.test import Client, SimpleTestCase, override_settings

from config.asgi import application
from game.session import session

# Humain loup : il est sollicité dès la première nuit, donc la partie scriptée
# l'attend au lieu de se terminer en quelques millisecondes s'il était tué d'emblée.
WOLF_ALICE = {"pseudo": "Alice", "role": "loup"}

FAST = dict(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5)


@override_settings(**FAST)
class ViewTests(SimpleTestCase):
    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def test_home_renders(self):
        self.assertContains(Client().get("/"), "Commencer une partie")

    def test_home_offers_the_role_choice(self):
        resp = Client().get("/")
        for value in ("aleatoire", "loup", "sorciere", "villageois"):
            self.assertContains(resp, f'value="{value}"')

    def test_chosen_role_is_given_to_the_human(self):
        owner = Client()
        for value in ("loup", "sorciere", "villageois"):
            owner.post("/nouvelle-partie/", {"pseudo": "Alice", "role": value})
            self.assertEqual(session.engine.state.players["human"].role.value, value)

    def test_unknown_or_random_role_choice_falls_back_to_random(self):
        owner = Client()
        for value in ("aleatoire", "dieu", ""):
            resp = owner.post("/nouvelle-partie/", {"pseudo": "Alice", "role": value})
            self.assertEqual(resp["Location"], "/jouer/")

    def test_reserved_pseudos_are_refused(self):
        for pseudo in ("Narrateur", "narrateur", "Sarah", " sarah "):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-reserve", resp["Location"])

    def test_reserved_pseudo_bypasses_are_refused(self):
        # SEC-04 : ponctuation, accents, casse et identifiants internes ne contournent plus la liste.
        for pseudo in ("Narrateur.", "NARRA-TEUR", "Inès", "INES", "ia_2", "IA 3", "human", "Hu-man"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-reserve", resp["Location"], pseudo)

    def test_pseudo_outside_the_whitelist_is_refused(self):
        # « Nаrrateur » avec un « а » cyrillique, chevrons, guillemets, emoji, ponctuation seule.
        for pseudo in ("Nаrrateur", "<b>Alice</b>", 'Al"ice', "Alice 🐺", "...", "'-'"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-invalide", resp["Location"], pseudo)

    def test_ordinary_pseudos_are_accepted(self):
        for pseudo in ("Alice", "Jean-Éloïse", "D'Artagnan", "Joueur 42", "Iness", "Narratrice"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertEqual(resp["Location"], "/jouer/", pseudo)
            session.abandon()

    def test_invalid_pseudo_error_is_explained(self):
        self.assertContains(Client().get("/?erreur=pseudo-invalide"), "que des lettres")

    def test_reserved_pseudo_error_is_explained(self):
        self.assertContains(Client().get("/?erreur=pseudo-reserve"), "déjà pris")

    def test_play_redirects_without_game(self):
        self.assertEqual(Client().get("/jouer/").status_code, 302)

    def test_empty_pseudo_is_refused(self):
        resp = Client().post("/nouvelle-partie/", {"pseudo": "  "})
        self.assertEqual(resp.status_code, 302)
        self.assertIn("erreur=pseudo", resp["Location"])

    def test_play_page_shows_ai_warning(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        self.assertContains(owner.get("/jouer/"), "Tous les autres joueurs sont des IA")

    def test_second_visitor_sees_game_in_progress(self):
        owner, other = Client(), Client()
        self.assertEqual(owner.post("/nouvelle-partie/", WOLF_ALICE).status_code, 302)
        self.assertEqual(owner.get("/jouer/").status_code, 200)
        self.assertContains(other.get("/"), "Partie déjà en cours")
        self.assertEqual(other.get("/jouer/").status_code, 302)
        self.assertContains(other.post("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"}, follow=True), "Partie déjà en cours")

    def test_owner_can_start_a_new_game_while_theirs_is_running(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        resp = owner.post("/nouvelle-partie/", {"pseudo": "Alice2", "role": "loup"})
        self.assertEqual(resp["Location"], "/jouer/")
        self.assertNotContains(owner.get("/"), "Partie déjà en cours")

    def test_no_resume_link_after_abandon(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        self.assertContains(owner.get("/"), "Reprendre ma partie")
        owner.post("/abandonner/")
        self.assertNotContains(owner.get("/"), "Reprendre ma partie")


@override_settings(**FAST)
class WebSocketTests(SimpleTestCase):
    # Channels recycle les connexions à la base (close_old_connections) à la fin d'un
    # consumer : pytest-django l'interdit dans un SimpleTestCase sans cette déclaration.
    databases = {"default"}

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    def _communicator(self, client):
        cookie = client.cookies["sessionid"].value
        headers = [(b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())]
        return WebsocketCommunicator(application, "/ws/game/", headers=headers)

    async def test_stranger_is_rejected(self):
        comm = WebsocketCommunicator(application, "/ws/game/", headers=[(b"origin", b"http://testserver")])
        connected, _ = await comm.connect()
        self.assertFalse(connected)

    # Débat d'une seconde : une partie peut durer jusqu'à 10 manches, et avec le
    # débat de 5 s du reste de la classe elle dépassait parfois l'échéance du
    # test sur une machine chargée (échec intermittent relevé par l'audit, QUAL-03).
    @override_settings(DEBATE_DURATION_S=1)
    async def test_owner_receives_state_and_can_answer(self):
        from asgiref.sync import sync_to_async

        client = Client()
        await sync_to_async(client.post)("/nouvelle-partie/", WOLF_ALICE)
        comm = self._communicator(client)
        connected, _ = await comm.connect()
        self.assertTrue(connected)

        first = await comm.receive_json_from()
        self.assertEqual(first["type"], "state")
        self.assertEqual(first["payload"]["me"]["pseudo"], "Alice")

        # Réponds à chaque demande de l'humain jusqu'à la fin de partie.
        answered = 0
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            msg = await comm.receive_json_from(timeout=15)
            payload = msg["payload"]
            if payload["phase"] == "terminee":
                break
            pending = payload["pending"]
            if not pending:
                continue
            reply = {"type": "answer", "request_id": pending["id"], "message": "bonjour", "accept": False}
            if pending["targets"] and pending["kind"] in ("vote", "wolf_kill"):
                reply.update(target=pending["targets"][0]["id"], accept=True)
            await comm.send_json_to(reply)
            answered += 1
        else:
            self.fail("la partie ne s'est pas terminée")
        self.assertGreater(answered, 0)
        self.assertIn(payload["winner"], ("loups", "villageois"))
        await comm.disconnect()


class HomeWarningTests(SimpleTestCase):
    def test_home_warns_that_all_other_players_are_ai(self):
        self.assertContains(Client().get("/"), "tous les autres joueurs sont des IA")

    def test_home_warns_about_the_cold_start(self):
        # QUAL-10 : mise en veille de l'offre gratuite signalée aux joueurs.
        self.assertContains(Client().get("/"), "jusqu'à une minute")


class PrivacyPageTests(SimpleTestCase):
    def test_privacy_page_covers_rgpd_and_ai_act(self):
        resp = Client().get("/confidentialite/")
        self.assertEqual(resp.status_code, 200)
        for text in ("RGPD", "AI Act", "sessionid", "csrftoken", "OpenRouter", "Groq", "CNIL"):
            self.assertContains(resp, text)

    def test_contact_email_shown_only_when_configured(self):
        self.assertNotContains(Client().get("/confidentialite/"), "mailto:")
        with override_settings(PRIVACY_CONTACT_EMAIL="privacy@example.org"):
            self.assertContains(Client().get("/confidentialite/"), "mailto:privacy@example.org")

    def test_home_links_to_privacy_page(self):
        resp = Client().get("/")
        self.assertContains(resp, "/confidentialite/")
        self.assertContains(resp, "en savoir plus sur la confidentialité et l'usage des données")


class SelfHostedFontsTests(SimpleTestCase):
    def test_pages_do_not_call_google_fonts(self):
        for url in ("/", "/confidentialite/"):
            body = Client().get(url).content.decode()
            self.assertNotIn("googleapis", body)
            self.assertNotIn("gstatic", body)

    def test_font_files_are_collectable_static_files(self):
        from django.contrib.staticfiles import finders

        for name in ("lilita-one-latin.woff2", "nunito-latin.woff2"):
            self.assertIsNotNone(finders.find(f"game/fonts/{name}"), name)


class SecurityHeadersTests(SimpleTestCase):
    """SEC-06 : politique de sécurité du contenu sur toutes les pages, sans script en ligne."""

    def test_pages_send_a_strict_content_security_policy(self):
        for url in ("/", "/confidentialite/", "/admin/login/"):
            csp = Client().get(url).headers.get("Content-Security-Policy", "")
            self.assertIn("default-src 'self'", csp, url)
            self.assertIn("script-src 'self'", csp, url)
            self.assertNotIn("unsafe-inline", csp, url)

    @override_settings(**FAST)
    def test_play_page_has_no_inline_event_handler(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        html = owner.get("/jouer/").content.decode()
        session.abandon()
        self.assertNotIn("onsubmit=", html)
        self.assertIn('data-confirm="Abandonner la partie ?"', html)


class HealthCheckTests(SimpleTestCase):
    """QUAL-11 : /healthz/ vérifie le moteur et le thread de jeu, pas seulement Django."""

    def tearDown(self):
        session.abandon()

    def test_healthy_without_game(self):
        session.abandon()
        response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    @override_settings(**FAST)
    def test_healthy_while_a_game_is_running(self):
        Client().post("/nouvelle-partie/", WOLF_ALICE)
        response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["partie_en_cours"])

    def test_unhealthy_when_the_game_thread_is_dead(self):
        from unittest import mock

        with mock.patch.object(session, "running", True), \
                mock.patch("game.views.threading.enumerate", return_value=[]):
            response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 503)
        self.assertIn("thread de jeu arrêté", response.json()["problemes"][0])

    def test_unhealthy_when_the_engine_is_broken(self):
        from unittest import mock

        with mock.patch("game.views.new_roster", side_effect=RuntimeError("cassé")):
            response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 503)
