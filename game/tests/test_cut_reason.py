"""FON-13 : quand le serveur coupe une partie, le joueur apprend pourquoi sur l'accueil."""
import re
import time
from pathlib import Path

from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.test import Client, SimpleTestCase, override_settings

from config.asgi import application
from engine.models import Phase
from game.consumers import GameConsumer
from game.session import CLOSE_ERASED, CLOSE_FORBIDDEN, CLOSE_INACTIVE, CLOSE_MAX_DURATION, session

MESSAGES = {
    CLOSE_INACTIVE: ("inactif", "pas répondu à plusieurs demandes"),
    CLOSE_MAX_DURATION: ("duree", "durée maximale"),
    CLOSE_ERASED: ("effacee", "effacée du serveur"),
}


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5,
                   IDLE_ABANDON_S=60)
class CloseCodeTests(SimpleTestCase):
    databases = {"default"}  # Channels recycle les connexions à la base (voir WebSocketTests)

    def setUp(self):
        session.abandon()
        session.reset()

    def tearDown(self):
        session.abandon()

    async def _open_tab(self):
        client = Client()
        await sync_to_async(client.post)("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})
        cookie = client.cookies["sessionid"].value
        tab = WebsocketCommunicator(application, "/ws/game/", headers=[
            (b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())])
        connected, _ = await tab.connect()
        self.assertTrue(connected)
        return client, tab

    async def _close_code(self, tab):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            out = await tab.receive_output(timeout=10)
            if out["type"] == "websocket.close":
                await tab.disconnect()
                return out.get("code")
        self.fail("l'onglet aurait dû être fermé")

    @override_settings(HUMAN_TIMEOUT_S=0.2, MAX_HUMAN_TIMEOUTS=1)
    async def test_inactive_player(self):
        _, tab = await self._open_tab()
        self.assertEqual(await self._close_code(tab), CLOSE_INACTIVE)

    @override_settings(MAX_GAME_DURATION_S=0.5)
    async def test_maximum_duration(self):
        _, tab = await self._open_tab()
        self.assertEqual(await self._close_code(tab), CLOSE_MAX_DURATION)

    async def test_finished_game_erased_after_the_retention_delay(self):
        _, tab = await self._open_tab()
        session.engine.state.phase = Phase.TERMINEE
        session.running = False
        await sync_to_async(session._purge_if_current)(session._gen)
        self.assertEqual(await self._close_code(tab), CLOSE_ERASED)

    async def test_abandon_by_the_player_needs_no_explanation(self):
        client, tab = await self._open_tab()
        await sync_to_async(client.post)("/abandonner/")
        self.assertEqual(await self._close_code(tab), CLOSE_FORBIDDEN)

    async def test_reason_survives_a_late_state_and_the_next_game(self):
        # Un état en file arrive avant le message de fermeture, et une autre partie a déjà démarré.
        session.start("alice", "Alice")
        old_id = session.game_id
        session._abandon_if_current(session._gen, "joueur inactif", CLOSE_INACTIVE)
        session.start("bob", "Bob")
        closed = []

        async def fake_close(code=None, reason=None):
            closed.append(code)

        for game_id in (old_id, "autre-partie"):
            consumer = GameConsumer()
            consumer.scope, consumer.game_id, consumer.close = {"session": {"player_key": "alice"}}, game_id, fake_close
            await consumer.game_state({"game_id": game_id, "payload": {}})
        self.assertEqual(closed, [CLOSE_INACTIVE, CLOSE_FORBIDDEN])


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0, HUMAN_TIMEOUT_S=30, DEBATE_DURATION_S=5)
class LostGameTests(SimpleTestCase):
    """FON-22 : au retour d'une longue coupure, play.js interroge /jouer/ pour savoir si la
    partie existe encore. Une redirection veut dire « non »."""

    def setUp(self):
        session.abandon()
        session.reset()
        self.addCleanup(session.abandon)

    def test_play_page_redirects_only_once_the_game_is_gone(self):
        client = Client()
        with self.settings(IDLE_ABANDON_S=60):
            client.post("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})
        self.assertEqual(client.get("/jouer/").status_code, 200)
        session._abandon_if_idle(session._gen)  # plus aucun onglet depuis IDLE_ABANDON_S
        self.assertRedirects(client.get("/jouer/"), "/", fetch_redirect_response=False)

    def test_the_lost_game_is_explained_on_the_home_page(self):
        script = (Path(settings.BASE_DIR) / "game/static/game/play.js").read_text(encoding="utf-8")
        self.assertIn('"/?erreur=perdue"', script)
        self.assertContains(Client().get("/?erreur=perdue"), "partie n'existe plus")


class CutMessageTests(SimpleTestCase):
    def test_each_reason_is_explained_on_the_home_page(self):
        for reason, text in MESSAGES.values():
            self.assertContains(Client().get(f"/?erreur={reason}"), text)
            self.assertNotContains(Client().get("/"), text)

    def test_the_browser_knows_every_code(self):
        script = (Path(settings.BASE_DIR) / "game/static/game/play.js").read_text(encoding="utf-8")
        table = re.search(r"CUT_REASONS = \{(.*?)\}", script).group(1)
        found = {int(code): reason for code, reason in re.findall(r'(\d+): "(\w+)"', table)}
        self.assertEqual(found, {code: reason for code, (reason, _) in MESSAGES.items()})
