import asyncio
import json
import time

from channels.testing import WebsocketCommunicator
from django.test import Client, SimpleTestCase, override_settings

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

    def test_no_resume_link_after_abandon(self):
        owner = Client()
        owner.post("/nouvelle-partie/", WOLF_ALICE)
        self.assertContains(owner.get("/"), "Reprendre ma partie")
        owner.post("/abandonner/")
        self.assertNotContains(owner.get("/"), "Reprendre ma partie")


@override_settings(**FAST)
class MalformedFrameTests(SimpleTestCase):
    """SEC-08 : une trame mal formée renvoie une erreur et la connexion reste utilisable."""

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
        deadline = time.monotonic() + 30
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
