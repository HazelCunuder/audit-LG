import asyncio
import json
import time

from channels.testing import WebsocketCommunicator
from django.test import Client, SimpleTestCase, TestCase, override_settings

from config.asgi import application
from game.session import session, start_limiter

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

    def test_pseudos_imitating_a_game_voice_are_refused(self):
        # SEC-15 : variantes acceptées par la comparaison exacte (preuve sec04_variantes.py).
        for pseudo in ("Le Narrateur", "Narrateur 2", "Narratrice", "Maître du jeu", "MJ", "Systeme",
                       "ia", "humain", "Inès2", "j1", "Organisateur", "Le modérateur", "Ines bis", "Sarah toi"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-reserve", resp["Location"], pseudo)

    def test_pseudo_outside_the_whitelist_is_refused(self):
        # « Nаrrateur » avec un « а » cyrillique, chevrons, guillemets, emoji, ponctuation seule.
        for pseudo in ("Nаrrateur", "<b>Alice</b>", 'Al"ice', "Alice 🐺", "...", "'-'"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-invalide", resp["Location"], pseudo)

    def test_ordinary_pseudos_are_accepted(self):
        # « Benjamin », « Schumann », « Mia » contiennent « mj », « human », « ia » : pas de faux refus (SEC-15).
        for pseudo in ("Alice", "Jean-Éloïse", "D'Artagnan", "Joueur 42", "Iness", "Benjamin", "Schumann", "Mia",
                       "Jo", "Sarahlou"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertEqual(resp["Location"], "/jouer/", pseudo)
            session.abandon()

    def test_typographic_and_extended_latin_pseudos_are_accepted(self):
        # FON-18 : apostrophe des claviers iOS et macOS, tirets typographiques, Œ, Ł, Đ.
        cases = {"O’Neil": "O'Neil", "Anne‑Marie": "Anne-Marie", "Anne–Marie": "Anne-Marie",
                 "Œdipe": "Œdipe", "Łukasz": "Łukasz", "Đorđe": "Đorđe", "Zoë\u00a0B": "Zoë B"}
        for raw, stored in cases.items():
            resp = Client().post("/nouvelle-partie/", {"pseudo": raw, "role": "loup"})
            self.assertEqual(resp["Location"], "/jouer/", raw)
            self.assertEqual(session.engine.state.players["human"].pseudo, stored)
            session.abandon()

    def test_extended_latin_cannot_imitate_a_reserved_name(self):
        # « ı » (i sans point) et « ł » sont ramenés à leur lettre de base pour la comparaison.
        for pseudo in ("ıa2", "Narrateur", "Hum-ań"):
            resp = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
            self.assertIn("erreur=pseudo-reserve", resp["Location"], pseudo)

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

    def test_abandon_forgets_the_player_key(self):
        """RGPD-04 : après « Abandonner », la clé de joueur est régénérée à la partie suivante."""
        client = Client()
        client.post("/nouvelle-partie/", WOLF_ALICE)
        old_key = client.session["player_key"]
        client.post("/abandonner/")
        self.assertNotIn("player_key", client.session)
        self.assertTrue(session.purged)
        self.assertFalse(session.active)
        client.post("/nouvelle-partie/", WOLF_ALICE)
        self.assertNotEqual(client.session["player_key"], old_key)

    def test_finished_game_can_be_erased_by_its_owner(self):
        client = Client()
        with self.settings(HUMAN_TIMEOUT_S=0.05, MAX_HUMAN_TIMEOUTS=0):
            client.post("/nouvelle-partie/", WOLF_ALICE)
            deadline = time.monotonic() + 20
            while not (session.finished and not session.running) and time.monotonic() < deadline:
                time.sleep(0.02)
        self.assertTrue(session.finished)
        client.post("/abandonner/")
        self.assertTrue(session.purged)
        self.assertFalse(session.active)

    def test_another_visitor_cannot_abandon_the_game(self):
        """Seul le propriétaire peut abandonner : sinon n'importe qui interromprait
        (et effacerait) la partie d'un autre (mutant M06 de la campagne QUAL-03)."""
        owner, intruder = Client(), Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        intruder.post("/abandonner/")
        self.assertTrue(session.running)
        self.assertFalse(session.purged)
        self.assertTrue(session.is_owner(owner.session["player_key"]))

    def test_no_resume_link_after_abandon(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        self.assertContains(owner.get("/"), "Reprendre ma partie")
        owner.post("/abandonner/")
        self.assertNotContains(owner.get("/"), "Reprendre ma partie")


@override_settings(**FAST)
class MalformedFrameTests(SimpleTestCase):
    """SEC-08 : une trame mal formée renvoie une erreur et la connexion reste utilisable."""

    # Comme WebSocketTests : consumer Channels, donc accès à la base déclaré pour pytest-django.
    databases = {"default"}

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    async def _connected_owner(self):
        from asgiref.sync import sync_to_async

        client = Client()
        await sync_to_async(client.post)("/nouvelle-partie/", WOLF_ALICE)
        cookie = client.cookies["sessionid"].value
        headers = [(b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())]
        comm = WebsocketCommunicator(application, "/ws/game/", headers=headers)
        connected, _ = await comm.connect()
        self.assertTrue(connected)
        await comm.receive_json_from()
        return comm

    async def _next_error(self, comm):
        while True:
            msg = await comm.receive_json_from(timeout=5)
            if msg["type"] == "error":
                return msg

    async def _wait_pending(self):
        deadline = time.monotonic() + 5
        while session.human.pending is None and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        return session.human.pending

    async def test_malformed_frames_get_an_error_without_crashing(self):
        comm = await self._connected_owner()
        frames = [
            {"text_data": "[1, 2, 3]"},
            {"text_data": "42"},
            {"text_data": "null"},
            {"text_data": "pas du json"},
            {"text_data": "{"},
            {"bytes_data": b"\x00\x01"},
            {"text_data": json.dumps({"type": "answer", "request_id": ["x"]})},
            {"text_data": json.dumps({"type": "answer", "message": "x" * 10_000})},
        ]
        for frame in frames:
            await comm.send_to(**frame)
            self.assertEqual((await self._next_error(comm))["message"], "Message invalide.", frame)

        # La connexion est toujours ouverte et le joueur peut encore jouer normalement.
        pending = await self._wait_pending()
        await comm.send_json_to({"type": "answer", "request_id": pending["id"], "target": ["ia_1"]})
        self.assertEqual((await self._next_error(comm))["message"], "Choisis une cible dans la liste.")
        await comm.send_json_to({"type": "answer", "request_id": pending["id"], "message": "valide",
                                 "target": pending["targets"][0]["id"]})
        deadline = time.monotonic() + 5
        while not [e for e in session.engine.state.wolf_room_log if e["text"] == "valide"]:
            self.assertLess(time.monotonic(), deadline, "la réponse valide n'a pas été jouée")
            await asyncio.sleep(0.02)
        await comm.disconnect()

    async def test_frame_whose_type_is_not_answer_is_ignored(self):
        """Seules les trames {"type": "answer"} sont des actions : une autre trame, même avec
        un request_id et une cible valides, ne doit jamais jouer à la place du joueur."""
        comm = await self._connected_owner()
        pending = await self._wait_pending()
        for frame_type in ("ping", "chat", None):
            frame = {"request_id": pending["id"], "message": "pas une réponse",
                     "target": pending["targets"][0]["id"]}
            if frame_type is not None:
                frame["type"] = frame_type
            await comm.send_json_to(frame)
        await asyncio.sleep(0.3)
        self.assertEqual(session.human.pending["id"], pending["id"])  # la demande attend toujours
        self.assertFalse([e for e in session.engine.state.wolf_room_log if e["author"] == "human"])
        await comm.disconnect()

    async def test_legitimate_long_message_is_not_refused(self):
        # Un message de 500 caractères (le maximum) entièrement en emojis reste sous la limite.
        comm = await self._connected_owner()
        pending = await self._wait_pending()
        await comm.send_json_to({"type": "answer", "request_id": pending["id"], "message": "🐺" * 500,
                                 "target": pending["targets"][0]["id"]})
        deadline = time.monotonic() + 5
        while not [e for e in session.engine.state.wolf_room_log if e["author"] == "human"]:
            self.assertLess(time.monotonic(), deadline, "le message légitime a été refusé")
            await asyncio.sleep(0.02)
        await comm.disconnect()


@override_settings(**FAST, MAX_GAMES_PER_IP_PER_HOUR=3)
class StartRateLimitTests(SimpleTestCase):
    """SEC-02 : une même IP ne peut pas lancer des parties en boucle."""

    def setUp(self):
        session.abandon()
        session.reset()
        start_limiter.clear()

    def tearDown(self):
        session.abandon()
        start_limiter.clear()

    def _start(self, ip="203.0.113.7"):
        return Client(REMOTE_ADDR=ip).post("/nouvelle-partie/", WOLF_ALICE)

    def test_fourth_game_in_an_hour_is_refused(self):
        for _ in range(3):
            self.assertEqual(self._start()["Location"], "/jouer/")
            session.abandon()
        resp = self._start()
        self.assertIn("erreur=limite", resp["Location"])
        self.assertFalse(session.running)

    def test_limit_is_per_ip(self):
        for _ in range(3):
            self._start()
            session.abandon()
        self.assertEqual(self._start(ip="198.51.100.2")["Location"], "/jouer/")

    def test_refused_starts_are_not_counted(self):
        self._start(ip="198.51.100.2")  # partie d'un autre joueur en cours
        for _ in range(5):
            self.assertNotEqual(self._start()["Location"], "/jouer/")
        session.abandon()
        self.assertEqual(self._start()["Location"], "/jouer/")

    def test_limit_error_is_explained(self):
        self.assertContains(Client().get("/?erreur=limite"), "Trop de parties")

    @override_settings(MAX_GAMES_PER_IP_PER_HOUR=None, FAKE_AI=True)
    def test_no_limit_by_default_with_fake_ai(self):
        for _ in range(5):
            self.assertEqual(self._start()["Location"], "/jouer/")
            session.abandon()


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
            if msg["type"] == "error":
                continue  # réponse arrivée après la fin du tour (le débat ne déborde plus, FON-04)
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

    async def test_old_tab_is_closed_and_never_sees_the_next_game(self):
        """SEC-01 : l'onglet d'Alice, resté ouvert, ne reçoit pas la partie de Bob."""
        from asgiref.sync import sync_to_async

        alice, bob = Client(), Client()
        await sync_to_async(alice.post)("/nouvelle-partie/", WOLF_ALICE)
        ws_alice = self._communicator(alice)
        connected, _ = await ws_alice.connect()
        self.assertTrue(connected)
        await ws_alice.receive_json_from()

        await sync_to_async(alice.post)("/abandonner/")
        await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"})
        self.assertEqual(session.engine.state.players["human"].pseudo, "Bob")

        # L'onglet d'Alice ne reçoit plus que d'éventuels états de sa propre partie,
        # puis la fermeture 4403.
        closed = False
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            out = await ws_alice.receive_output(timeout=5)
            if out["type"] == "websocket.close":
                closed = True
                self.assertEqual(out.get("code"), 4403)
                break
            self.assertNotIn('"Bob"', out.get("text", ""))
        self.assertTrue(closed, "l'onglet de l'ancienne partie aurait dû être fermé")
        await ws_alice.disconnect()

    async def test_old_tab_cannot_answer_for_the_next_player(self):
        """SEC-01 : une action envoyée par un onglet d'une partie remplacée est refusée."""
        from asgiref.sync import sync_to_async

        from game.consumers import GameConsumer

        alice, bob = Client(), Client()
        await sync_to_async(alice.post)("/nouvelle-partie/", WOLF_ALICE)
        ws_alice = self._communicator(alice)
        await ws_alice.connect()
        await ws_alice.receive_json_from()
        old_game_id = session.game_id
        alice_key = alice.session["player_key"]  # oubliée à l'abandon (RGPD-04)

        await sync_to_async(alice.post)("/abandonner/")
        await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"})
        self.assertNotEqual(session.game_id, old_game_id)

        # Consumer suivant l'ancienne partie, appelé directement : même si le message
        # de fermeture n'était pas encore arrivé, l'action ne doit jamais être jouée.
        consumer = GameConsumer()
        consumer.scope = {"session": {"player_key": alice_key}}
        consumer.game_id = old_game_id
        closed = []

        async def fake_close(code=None, reason=None):
            closed.append(code)

        consumer.close = fake_close
        deadline = time.monotonic() + 5
        while session.human.pending is None and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        pending = session.human.pending
        self.assertIsNotNone(pending)
        await consumer.receive_json({
            "type": "answer", "request_id": pending["id"], "message": "écrit par Alice",
            "target": pending["targets"][0]["id"],
        })
        self.assertEqual(closed, [4403])
        self.assertFalse([e for e in session.engine.state.wolf_room_log if e["author"] == "human"])
        await ws_alice.disconnect()

    async def test_owner_restarting_closes_the_tab_of_their_previous_game(self):
        """SEC-01 : relancer une partie ferme aussi les onglets de sa propre ancienne partie."""
        from asgiref.sync import sync_to_async

        client = Client()
        await sync_to_async(client.post)("/nouvelle-partie/", WOLF_ALICE)
        old_tab = self._communicator(client)
        await old_tab.connect()
        await old_tab.receive_json_from()
        await sync_to_async(client.post)("/nouvelle-partie/", WOLF_ALICE)

        new_tab = self._communicator(client)
        connected, _ = await new_tab.connect()
        self.assertTrue(connected)
        while True:
            out = await old_tab.receive_output(timeout=5)
            if out["type"] == "websocket.close":
                self.assertEqual(out.get("code"), 4403)
                break
        await old_tab.disconnect()
        self.assertEqual(session.clients, 1)  # l'ancien onglet ne compte pas pour la nouvelle partie
        await new_tab.disconnect()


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

    def test_privacy_page_matches_what_the_code_does(self):
        """RGPD-01 : la page décrivait une application sans base de données,
        OpenRouter en fournisseur principal et un rôle jamais transmis."""
        body = Client().get("/confidentialite/").content.decode()
        self.assertNotIn("pas de base de données", body)
        self.assertIn("base de données", body)
        # Groq est appelé en premier, OpenRouter seulement en repli (game/providers.py).
        self.assertLess(body.index("Groq"), body.index("OpenRouter"))
        self.assertNotIn("Ne leur sont pas transmis :</em> ton rôle", body)
        self.assertNotIn("quitter la page", body)
        self.assertNotIn("4 novembre 2026", body)

    def test_privacy_page_describes_erasure_and_ip_retention_as_coded(self):
        """RGPD-01 (suivi) : la page doit suivre RGPD-04 (effacement à l'abandon,
        partie terminée gardée GAME_RETENTION_S) et SEC-02 (IP gardée une heure)."""
        from django.conf import settings

        from game import session as session_module

        body = Client().get("/confidentialite/").content.decode()
        self.assertIn(f"{session_module.DEFAULT_GAME_RETENTION_S // 60} minutes (écran de fin)", body)
        self.assertIn(f"{session_module.max_game_duration_s() // 60:.0f} minutes", body)
        self.assertIn(f"plus de {settings.IDLE_ABANDON_S:.0f} secondes", body)
        self.assertEqual(session_module.DEFAULT_MAX_HUMAN_TIMEOUTS, 3)
        self.assertIn("trois tours sans réponse", body)
        self.assertEqual(session_module.START_WINDOW_S, 3600)
        self.assertIn("pendant 1 heure", body)
        # Affirmations devenues fausses depuis RGPD-04 et SEC-02.
        self.assertNotIn("L'application ne les enregistre pas", body)
        self.assertNotIn("jusqu'à ce qu'une nouvelle partie soit lancée", body)

    def test_privacy_page_names_recipients_and_transfer_safeguard(self):
        """RGPD-03 (art. 13.1.f) : destinataires, pays et mécanisme de transfert."""
        resp = Client().get("/confidentialite/")
        for text in ("Groq, Inc.", "OpenRouter, Inc.", "États-Unis", "clauses contractuelles types", "2021/914"):
            self.assertContains(resp, text)

    def test_home_tells_where_messages_are_sent_before_starting(self):
        self.assertContains(Client().get("/"), "IA situés aux États-Unis (Groq, OpenRouter)")

    def test_minimum_age_is_shown_on_home_and_privacy_page(self):
        """RGPD-05 : âge minimum affiché, configurable."""
        with override_settings(MINIMUM_AGE=16):
            self.assertContains(Client().get("/"), "16 ans et plus")
            self.assertContains(Client().get("/confidentialite/"), "Âge minimum : 16 ans")


class PrivacyPageMatchesCodeTests(TestCase):
    """RGPD-08 a et RGPD-09 : chaque affirmation de la page est reliée au code."""

    def test_admin_login_failures_are_stored_as_the_page_says(self):
        """La base ne garde pas seulement des compteurs de coût : django-axes y
        enregistre chaque échec de connexion à l'admin, sans mot de passe ni IP."""
        from axes.models import AccessAttempt
        from django.urls import reverse

        wrong_password = "MotDePasse-Secret-42"  # gitleaks:allow (faux mot de passe du test)
        Client().post(reverse("admin:login"), {"username": "studio", "password": wrong_password})
        attempt = AccessAttempt.objects.get()
        self.assertEqual(attempt.username, "studio")
        self.assertIsNone(attempt.ip_address)
        self.assertNotIn(wrong_password, attempt.post_data)

        body = Client().get("/confidentialite/").content.decode()
        self.assertIn("tentatives de connexion échouées à l'espace d'administration", body)
        self.assertIn("identifiant saisi, navigateur, page et heure de chaque échec", body)
        self.assertIn("Le mot de passe saisi et l'adresse IP ne sont pas enregistrés", body)
        self.assertNotIn("garde seulement des compteurs de coût anonymes (aucun pseudo, aucun message).", body)

    def test_admin_login_failures_retention_matches_axes_settings(self):
        from django.conf import settings

        self.assertTrue(settings.AXES_RESET_ON_SUCCESS)
        self.assertEqual(settings.AXES_COOLOFF_TIME, 1)
        body = Client().get("/confidentialite/").content.decode()
        self.assertIn("effacées dès que l'identifiant concerné se connecte avec succès", body)
        self.assertIn("une fois le blocage d'une heure écoulé", body)

    def test_page_lists_votes_wolf_proposals_and_witch_target_as_sent_to_ais(self):
        body = Client().get("/confidentialite/").content.decode()
        for text in ("<strong>tes votes</strong>", "<strong>tes propositions de victime</strong>",
                     "transmise à la sorcière si c'est une IA"):
            self.assertIn(text, body)

    def test_logged_events_are_the_ones_the_code_logs(self):
        """La page annonçait le « début » de partie journalisé : il ne l'est pas."""
        import inspect

        from game import session as session_module

        source = inspect.getsource(session_module)
        self.assertIn('logger.info("Partie %s terminée"', source)
        self.assertIn('logger.info("Partie %s abandonnée', source)
        self.assertNotRegex(source, r'logger\.info\("Partie %s (lancée|commencée|démarrée)')
        body = Client().get("/confidentialite/").content.decode()
        self.assertIn("(fin ou abandon de la partie, erreurs)", body)
        self.assertNotIn("(début, fin, erreurs)", body)

    def test_transfer_safeguards_are_not_claimed_as_confirmed(self):
        """RGPD-09 : aucune confirmation des clauses contractuelles types n'a été obtenue."""
        body = Client().get("/confidentialite/").content.decode()
        self.assertNotIn("prévues par les conditions de traitement des données de chaque prestataire", body)
        self.assertIn("Nous n'avons pas encore obtenu de chaque prestataire la confirmation", body)
        self.assertIn("OpenRouter ne signe d'accord de traitement des données qu'avec ses clients", body)

    def test_legal_notice_does_not_promise_a_tool_that_does_not_exist(self):
        """RGPD-08 a : aucun outil ne permet à l'éditeur d'interrompre une partie."""
        self.assertNotContains(Client().get("/mentions-legales/"), "interrompre une partie")


LEGAL = dict(
    PRIVACY_CONTACT_EMAIL="contact@example.org",
    LEGAL_PUBLISHER="Studio Test",
    LEGAL_PUBLISHER_ADDRESS="1 rue de l'Exemple, 75000 Paris",
    LEGAL_PUBLICATION_DIRECTOR="Camille Exemple",
)


class LegalNoticeTests(SimpleTestCase):
    """RGPD-02 : mentions légales (LCEN, art. 1-1) et contact obligatoires."""

    @override_settings(**LEGAL)
    def test_legal_notice_names_publisher_director_and_host(self):
        resp = Client().get("/mentions-legales/")
        self.assertEqual(resp.status_code, 200)
        for text in ("Studio Test", "1 rue de l&#x27;Exemple", "Camille Exemple",
                     "mailto:contact@example.org", "Render Services, Inc.",
                     "525 Brannan Street", "+1 415-319-8186"):
            self.assertContains(resp, text)

    def test_every_page_links_to_the_legal_notice(self):
        from django.template.loader import render_to_string
        from django.test import RequestFactory

        for url in ("/", "/confidentialite/"):
            self.assertContains(Client().get(url), "/mentions-legales/", msg_prefix=url)
        play = render_to_string("game/play.html", request=RequestFactory().get("/jouer/"))
        self.assertIn("/mentions-legales/", play)

    def test_privacy_page_names_the_publisher_as_controller(self):
        with override_settings(LEGAL_PUBLISHER="Studio Test"):
            self.assertContains(Client().get("/confidentialite/"), "Studio Test")

    def test_usage_rules_are_published_and_accepted_before_playing(self):
        """SEC-07 : clause d'usage dans les mentions légales, liée sous le formulaire."""
        self.assertContains(Client().get("/mentions-legales/"), 'id="regles"')
        self.assertContains(Client().get("/"), "/mentions-legales/#regles")

    def test_hateful_pseudo_is_refused(self):
        resp = Client().post("/nouvelle-partie/", {"pseudo": "Sale Juif"})
        self.assertRedirects(resp, "/?erreur=pseudo-refuse", fetch_redirect_response=False)

    def test_deploy_check_requires_contact_and_legal_settings(self):
        from game.checks import legal_settings_check

        with override_settings(PRIVACY_CONTACT_EMAIL="", LEGAL_PUBLISHER_ADDRESS="", LEGAL_PUBLICATION_DIRECTOR=""):
            ids = [e.id for e in legal_settings_check(None)]
        self.assertEqual(ids, ["game.E001"] * 3)
        with override_settings(**LEGAL):
            self.assertEqual(legal_settings_check(None), [])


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
        from types import SimpleNamespace
        from unittest import mock

        # Session factice : modifier la vraie était instable, car le thread d'une partie
        # d'un test précédent pouvait remettre `running` à False en se terminant.
        with mock.patch("game.views.session", SimpleNamespace(running=True, stalled_for=lambda: 0.0)), \
                mock.patch("game.views.threading.enumerate", return_value=[]):
            response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 503)
        self.assertIn("thread de jeu arrêté", response.json()["problemes"][0])

    @override_settings(**FAST, GAME_STALL_S=300)
    def test_unhealthy_when_a_running_game_no_longer_progresses(self):
        # QUAL-25 : thread vivant mais bloqué (appel qui ne rend jamais la main) : 200 avant.
        Client().post("/nouvelle-partie/", WOLF_ALICE)
        session.last_progress -= 1000  # aucune avancée depuis plus de 16 min
        response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 503)
        self.assertIn("bloquée depuis", response.json()["problemes"][0])
        session._notify()  # la partie avance de nouveau
        self.assertEqual(Client().get("/healthz/").status_code, 200)

    def test_a_finished_game_is_never_reported_as_stalled(self):
        session.abandon()
        session.last_progress -= 10_000
        self.assertEqual(Client().get("/healthz/").status_code, 200)

    def test_unhealthy_when_the_engine_is_broken(self):
        from unittest import mock

        with mock.patch("game.views.new_roster", side_effect=RuntimeError("cassé")):
            response = Client().get("/healthz/")
        self.assertEqual(response.status_code, 503)


class ContrastTests(SimpleTestCase):
    """QUAL-07 : le bandeau « tous les autres joueurs sont des IA » (AI Act)
    utilise --color-blood-light sur fond noir ; WCAG 2 AA exige 4,5:1."""

    @staticmethod
    def _luminance(hexa: str) -> float:
        channels = [int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    def _ratio(self, fg: str, bg: str) -> float:
        high, low = sorted((self._luminance(fg), self._luminance(bg)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    def test_ai_warning_colour_meets_wcag_aa_on_black_and_ink(self):
        import re
        from pathlib import Path

        css = (Path(__file__).resolve().parents[1] / "styles" / "source.css").read_text(encoding="utf-8")
        colour = lambda name: re.search(rf"--color-{name}:\s*#([0-9a-fA-F]{{6}})", css).group(1)
        for background in ("000000", colour("ink")):
            self.assertGreaterEqual(self._ratio(colour("blood-light"), background), 4.5, background)


class ResponsiveLayoutTests(SimpleTestCase):
    """Garde-fous de mise en page, mesurés dans un navigateur (voir PR) :
    les classes Tailwind ci-dessous corrigent un débordement observé."""

    def test_role_selector_uses_two_columns_in_the_narrow_desktop_panel(self):
        # QUAL-08 : entre 1024 et 1280 px, la page passe en deux colonnes et
        # 4 boutons par ligne ne tiennent plus dans le panneau.
        self.assertContains(Client().get("/"), "sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4")

    def test_player_list_uses_one_column_on_small_phones(self):
        # QUAL-12 : à 390 px, deux colonnes tronquaient « Pseudo (toi) ».
        from django.template.loader import render_to_string
        from django.test import RequestFactory

        play = render_to_string("game/play.html", request=RequestFactory().get("/jouer/"))
        self.assertIn('id="players" class="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-1"', play)


class ErrorPagesTests(SimpleTestCase):
    """QUAL-17 : pages d'erreur aux couleurs du jeu, favicon déclaré."""

    def test_unknown_url_renders_the_game_404_page(self):
        resp = Client().get("/cette-page-n-existe-pas/")
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, "Page introuvable", status_code=404)
        self.assertContains(resp, "css/tailwind.css", status_code=404)

    def test_server_error_renders_the_game_500_page(self):
        from django.test import RequestFactory
        from django.views.defaults import server_error

        resp = server_error(RequestFactory().get("/"))
        self.assertEqual(resp.status_code, 500)
        self.assertIn("Erreur du serveur", resp.content.decode())

    def test_pages_declare_a_collectable_favicon(self):
        from django.contrib.staticfiles import finders

        self.assertContains(Client().get("/"), 'rel="icon"')
        self.assertIsNotNone(finders.find("game/favicon.svg"))


class MoreErrorPagesTests(SimpleTestCase):
    """QUAL-24 : pages 400 et 403 du jeu (dont l'échec CSRF), sans style en ligne
    bloqué par la CSP ; bandeaux de la page de jeu dans une zone repère."""

    def _assert_game_page(self, resp, status, title):
        self.assertEqual(resp.status_code, status)
        body = resp.content.decode() if hasattr(resp, "content") else resp
        self.assertIn(title, body)
        self.assertIn("css/tailwind.css", body)
        self.assertIn('rel="icon"', body)
        self.assertNotIn("<style", body)

    def test_csrf_failure_renders_the_game_page(self):
        resp = Client(enforce_csrf_checks=True).post("/nouvelle-partie/", {"pseudo": "Alice"})
        self._assert_game_page(resp, 403, "Formulaire expiré")

    def test_bad_request_renders_the_game_page(self):
        from django.test import RequestFactory
        from django.views.defaults import bad_request

        self._assert_game_page(bad_request(RequestFactory().get("/"), Exception()), 400, "Requête invalide")

    def test_permission_denied_renders_the_game_page(self):
        from django.test import RequestFactory
        from django.views.defaults import permission_denied

        self._assert_game_page(permission_denied(RequestFactory().get("/"), Exception()), 403, "Accès refusé")

    def test_play_page_banners_are_inside_landmarks(self):
        import re

        from django.template.loader import render_to_string
        from django.test import RequestFactory

        html = render_to_string("game/play.html", request=RequestFactory().get("/jouer/"))
        header = re.search(r"<header\b.*?</header>", html, re.S).group(0)
        for marker in ("Tous les autres joueurs sont des IA", 'id="ai-budget-banner"', 'id="conn"'):
            self.assertIn(marker, header)
        self.assertIn('id="last-event" aria-label="Dernier événement"', html)
        self.assertNotIn("{#", html)
