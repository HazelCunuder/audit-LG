"""FON-06 — Une trame WebSocket mal formée fait planter le consumer
(game/consumers.py:35-40, game/providers.py:100-122) au lieu de renvoyer une
erreur propre : `content.get` sur une liste JSON, cible non hachable dans un set.
"""
import asyncio

from _bootstrap import setup, verdict

setup()

from asgiref.sync import sync_to_async  # noqa: E402
from channels.testing import WebsocketCommunicator  # noqa: E402
from django.test import Client  # noqa: E402

from config.asgi import application  # noqa: E402
from game.session import session  # noqa: E402


async def try_frame(frame, label):
    owner = Client()
    await sync_to_async(owner.post)("/nouvelle-partie/", {"pseudo": "Alice", "role": "loup"})
    cookie = owner.cookies["sessionid"].value
    comm = WebsocketCommunicator(application, "/ws/game/", headers=[
        (b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())])
    await comm.connect()
    pending = None
    while not pending:
        pending = (await comm.receive_json_from(timeout=5))["payload"].get("pending")
    if callable(frame):
        frame = frame(pending)
    await comm.send_json_to(frame)
    try:
        while True:
            msg = await comm.receive_json_from(timeout=2)
            if msg["type"] == "error":
                verdict(False, f"{label} : erreur propre renvoyée ({msg['message']})")
                break
    except Exception as exc:  # l'exception du consumer remonte par le communicator
        verdict(True, f"{label} : le consumer plante -> {type(exc).__name__}: {exc}")
    session.abandon()


async def main():
    await try_frame([1, 2], "trame JSON '[1, 2]'")
    await try_frame(lambda p: {"type": "answer", "request_id": p["id"], "target": ["ia_1"]},
                    "réponse avec cible ['ia_1']")


asyncio.run(main())
