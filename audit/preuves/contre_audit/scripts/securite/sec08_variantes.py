"""Contre-audit SEC-08 : trames inattendues envoyées par le propriétaire."""
import asyncio, sys
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
setup(FAKE_AI_DELAY_S="0.01", PHASE_PAUSE_S="0", HUMAN_TIMEOUT_S="30", IDLE_ABANDON_S="30")
import logging; logging.disable(logging.CRITICAL)
from channels.testing import WebsocketCommunicator
from engine.models import Role
from game.consumers import GameConsumer
from game.session import session

FRAMES = [
    ("binaire", dict(bytes_data=b"\x00\x01")),
    ("> 8 Ko", dict(text_data='{"type":"answer","message":"' + "a" * 9000 + '"}')),
    ("JSON invalide", dict(text_data="{")),
    ("liste", dict(text_data="[1,2]")),
    ("chaîne JSON", dict(text_data='"x"')),
    ("request_id int", dict(text_data='{"type":"answer","request_id":5}')),
    ("cible objet", dict(text_data='{"type":"answer","request_id":"PENDING","target":{"a":1}}')),
    ("message liste", dict(text_data='{"type":"answer","request_id":"PENDING","message":["x"]}')),
    ("NaN", dict(text_data='{"type":"answer","request_id":NaN}')),
    ("imbrication 3000", dict(text_data="[" * 3000 + "]" * 3000)),
    ("trame après tout ça", dict(text_data='{"type":"ping"}')),
]

async def main():
    session.start("cle", "Testeur", Role.LOUP)
    com = WebsocketCommunicator(GameConsumer.as_asgi(), "/ws/game/")
    com.scope["session"] = {"player_key": "cle"}
    await com.connect(); await com.receive_json_from()
    for _ in range(100):
        if session.human.pending: break
        await asyncio.sleep(0.05)
    pid = session.human.pending["id"] if session.human.pending else "?"
    for label, kw in FRAMES:
        if "text_data" in kw: kw = {"text_data": kw["text_data"].replace("PENDING", pid)}
        await com.send_to(**kw)
        await asyncio.sleep(0.15)
        if com.future.done():
            exc = com.future.exception() if not com.future.cancelled() else None
            print(f"   {label:22} -> CONNEXION TERMINÉE : {type(exc).__name__ if exc else 'annulée'} {str(exc)[:60] if exc else ''}")
            break
        outs = []
        while not await com.receive_nothing(timeout=0.05):
            o = await com.receive_output(timeout=1)
            if o.get("type") == "websocket.send" and '"state"' in o.get("text", "")[:20]:
                continue
            outs.append(o.get("text", o)[:70] if isinstance(o.get("text"), str) else o)
        print(f"   {label:22} -> {outs or 'aucune réponse (ignorée)'}")
    session.abandon()

asyncio.run(main())
