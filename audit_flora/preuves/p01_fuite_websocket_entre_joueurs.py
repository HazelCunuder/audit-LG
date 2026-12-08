<<<<<<< HEAD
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

from _bootstrap import setup, verdict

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
    for _ in range(60):
        msg = await ws_alice.receive_json_from(timeout=5)
        payload = msg.get("payload", {})
        if payload.get("me", {}).get("pseudo") == "Bob" and payload.get("pending"):
            leaked = payload
            break
    verdict(leaked is not None, "le socket d'Alice reçoit l'état privé de la partie de Bob")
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
    await ws_alice.disconnect()

=======
# Lancer depuis la racine du dépôt : python audit/preuves/p01_fuite_websocket_entre_joueurs.py
"""Preuve : un onglet resté ouvert après SA partie reçoit l'état de la partie
SUIVANTE (lancée par un autre joueur) et peut jouer à sa place."""
import asyncio, os, sys, time
sys.path.insert(0, os.getcwd())
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", FAKE_AI="1", FAKE_AI_DELAY_S="0.05",
                  PHASE_PAUSE_S="0.05", HUMAN_TIMEOUT_S="5", DEBATE_DURATION_S="5")
import django; django.setup()
from django.conf import settings
from django.contrib.sessions.backends.signed_cookies import SessionStore
from channels.testing import WebsocketCommunicator
from config.asgi import application
from game.session import session
from engine.models import Role

def cookie(key):
    s = SessionStore(); s["player_key"] = key; s.save()
    return [(b"cookie", f"sessionid={s.session_key}".encode()), (b"origin", b"http://localhost")]

async def main():
    # 1. Alice joue et finit (ici : abandonne) sa partie, mais garde l'onglet ouvert.
    session.start("cle-alice", "Alice", Role.VILLAGEOIS)
    alice = WebsocketCommunicator(application, "/ws/game/", headers=cookie("cle-alice"))
    ok, _ = await alice.connect(); assert ok
    await alice.receive_json_from(timeout=2)
    session.abandon()
    # 2. Bob arrive, le serveur n'est plus "occupé" : il lance SA partie, rôle loup.
    assert session.start("cle-bob", "Bob", Role.LOUP), "Bob refusé"
    # 3. L'onglet d'Alice reçoit l'état de Bob.
    leaked = None
    for _ in range(80):
        msg = await alice.receive_json_from(timeout=3)
        p = msg.get("payload", {})
        if p.get("me", {}).get("pseudo") == "Bob":
            leaked = p
            if p.get("pending"): break
    print("Alice voit la partie de :", leaked["me"]["pseudo"], "| rôle de Bob :", leaked["me"]["role"],
          "| loups :", leaked["wolf_mates"])
    pend = leaked.get("pending")
    if pend:
        tgt = pend["targets"][0]["id"] if pend["targets"] else None
        await alice.send_json_to({"type": "answer", "request_id": pend["id"], "target": tgt,
                                  "message": "message écrit par ALICE au nom de Bob"})
        await asyncio.sleep(1)
        log = session.engine.state.wolf_room_log + session.engine.state.main_room_log
        print("Action injectée par Alice acceptée :", any("ALICE" in (e["text"] or "") for e in log))
    session.abandon(); await alice.disconnect()
>>>>>>> audit_Flora

asyncio.run(main())
