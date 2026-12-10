"""SEC-01 — Un ancien joueur reste abonné au salon WebSocket global et reçoit
(puis pilote) la partie du joueur suivant.

Scénario :
1. Alice lance une partie, ouvre /jouer/ (WebSocket connecté), puis abandonne
   (ou termine sa partie) en laissant l'onglet ouvert.
2. Bob lance une nouvelle partie depuis un autre navigateur.
3. Le socket d'Alice reçoit l'état complet de Bob (rôle secret, salon des loups)
   et peut répondre à sa place : la propriété n'est vérifiée qu'à la connexion
   (game/consumers.py:17), jamais à la réception d'un message (l.35-40), et le
   groupe de diffusion est unique pour tout le serveur (GROUP = "game").
"""
import asyncio

from _commun import setup, verdict

setup()

from asgiref.sync import sync_to_async  # noqa: E402
from channels.testing import WebsocketCommunicator  # noqa: E402
from django.test import Client  # noqa: E402

from config.asgi import application  # noqa: E402
from game.session import session  # noqa: E402


def ws_for(client):
    cookie = client.cookies["sessionid"].value
    headers = [(b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())]
    return WebsocketCommunicator(application, "/ws/game/", headers=headers)


async def main():
    alice, bob = Client(), Client()
    await sync_to_async(alice.post)("/nouvelle-partie/", {"pseudo": "Alice", "role": "villageois"})
    ws_alice = ws_for(alice)
    connected, _ = await ws_alice.connect()
    print("Alice connectée à sa partie :", connected)
    await ws_alice.receive_json_from()

    await sync_to_async(alice.post)("/abandonner/")  # Alice abandonne, onglet laissé ouvert
    await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"})
    print("Propriétaire de la partie en cours = Bob :", session.engine.state.players["human"].pseudo == "Bob")

    leaked = None
    closed = False
    for _ in range(60):
        try:
            msg = await ws_alice.receive_json_from(timeout=5)
        except AssertionError:  # le serveur a fermé le socket d'Alice (correction SEC-01)
            closed = True
            break
        payload = msg.get("payload", {})
        if payload.get("me", {}).get("pseudo") == "Bob" and payload.get("pending"):
            leaked = payload
            break
    verdict(leaked is not None, "le socket d'Alice reçoit l'état privé de la partie de Bob")
    if closed:
        print("   le serveur a fermé le socket d'Alice quand elle a cessé d'être propriétaire")
    if leaked:
        print("   rôle secret de Bob vu par Alice :", leaked["me"]["role_label"])
        print("   alliés loups de Bob vus par Alice :", leaked["wolf_mates"])
        print("   demande en attente destinée à Bob :", leaked["pending"]["kind"], "-", leaked["pending"]["prompt"])

        pending = leaked["pending"]
        await ws_alice.send_json_to({
            "type": "answer", "request_id": pending["id"],
            "message": "Message écrit par Alice au nom de Bob", "target": pending["targets"][0]["id"],
        })
        await asyncio.sleep(0.5)
        injected = [e for e in session.engine.state.wolf_room_log if e["author"] == "human"]
        verdict(bool(injected), "Alice a joué à la place de Bob (message enregistré sous l'identité de Bob)")
        if injected:
            print("   entrée du salon des loups :", injected[0])
    session.abandon()
    if not closed:
        await ws_alice.disconnect()


asyncio.run(main())
