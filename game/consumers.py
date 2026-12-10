import asyncio
import json
import time

from channels.generic.websocket import AsyncJsonWebsocketConsumer

from game.session import CLOSE_FORBIDDEN, session

# Taille maximale d'une trame reçue (SEC-08). Une réponse légitime fait quelques
# centaines d'octets (message de 500 caractères au plus, même entièrement échappé).
MAX_FRAME_BYTES = 8 * 1024
INVALID_FRAME = "Message invalide."


class GameConsumer(AsyncJsonWebsocketConsumer):
    """Une connexion suit une seule partie : celle en cours au moment où elle s'ouvre.

    Elle rejoint le groupe propre à cette partie (`game-<identifiant>`). Le droit
    d'accès (propriétaire de la partie en cours, cookie de session) est vérifié à
    la connexion, puis de nouveau à chaque état envoyé et à chaque action reçue :
    un onglet resté ouvert sur une partie remplacée est fermé (code 4403) au lieu
    de recevoir ou de piloter la partie suivante (SEC-01).
    """

    game_id: str | None = None
    group: str | None = None

    def _player_key(self) -> str | None:
        return self.scope["session"].get("player_key")

    def _allowed(self) -> bool:
        return session.is_current(self.game_id, self._player_key())

    async def _close(self) -> None:
        """Ferme l'onglet en disant pourquoi si le serveur a coupé sa partie (FON-13). Le code
        est lu dans la session, pas dans le message de fermeture : un état resté dans la file
        peut arriver avant ce message, et l'onglet se fermerait sans la raison."""
        await self.close(code=session.close_code(self.game_id))

    async def connect(self):
        key = self._player_key()
        if not session.is_owner(key):
            await self.close(code=CLOSE_FORBIDDEN)
            return
        self.game_id, self.group = session.game_id, session.group
        session.loop = asyncio.get_running_loop()
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        self.counted = True
        session.client_connected(self.game_id)
        if not self._allowed():  # une autre partie a démarré pendant la connexion
            await self._close()
            return
        await self.send_json({"type": "state", "payload": session.snapshot(), "server_time": time.time()})

    async def disconnect(self, code):
        if getattr(self, "counted", False):
            session.client_disconnected(self.game_id)
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def game_state(self, event):
        if event.get("game_id") != self.game_id or not self._allowed():
            await self._close()
            return
        await self.send_json({"type": "state", "payload": event["payload"], "server_time": time.time()})

    async def game_closed(self, event):
        await self._close()

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        """Décode la trame reçue sans jamais faire planter la connexion (SEC-08) :
        trame binaire, trop grosse ou JSON invalide -> erreur renvoyée au client."""
        if not self._allowed():
            await self._close()
            return
        if text_data is None or len(text_data.encode("utf-8", "surrogatepass")) > MAX_FRAME_BYTES:
            await self._invalid()
            return
        try:
            content = json.loads(text_data)
        except ValueError:
            await self._invalid()
            return
        await self.receive_json(content, **kwargs)

    async def receive_json(self, content, **kwargs):
        if not self._allowed():
            await self._close()
            return
        if not isinstance(content, dict):
            await self._invalid()
            return
        if content.get("type") != "answer" or session.human is None:
            return
        request_id = content.get("request_id", "")
        if not isinstance(request_id, str):
            await self._invalid()
            return
        human = session.human  # lu une seule fois : une purge peut l'effacer
        if human is None:
            return
        error = human.submit(request_id, content)
        if error:
            await self.send_json({"type": "error", "message": error})

    async def _invalid(self) -> None:
        await self.send_json({"type": "error", "message": INVALID_FRAME})
