"""Contre-audit SEC-01 (compteur) : l'onglet resté ouvert d'Alice ne doit plus maintenir
en vie la partie de Bob lancée sans navigateur."""
import asyncio, sys, time
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
setup(IDLE_ABANDON_S="0.5", FAKE_AI_DELAY_S="0.05")
import logging; logging.disable(logging.CRITICAL)
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import Client
from config.asgi import application
from game.session import session

async def main():
    alice, bob = Client(), Client()
    await sync_to_async(alice.post)("/nouvelle-partie/", {"pseudo": "Alice"})
    ws = WebsocketCommunicator(application, "/ws/game/", headers=[(b"origin", b"http://testserver"), (b"cookie", f"sessionid={alice.cookies['sessionid'].value}".encode())])
    await ws.connect(); await ws.receive_json_from()
    await sync_to_async(alice.post)("/abandonner/")
    await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob"})
    print("juste après le départ de Bob : clients =", session.clients, "minuteur armé =", session._idle_timer is not None)
    await asyncio.sleep(1.5)
    print("après 3 x IDLE_ABANDON_S : partie de Bob en cours =", session.running)

asyncio.run(main())
