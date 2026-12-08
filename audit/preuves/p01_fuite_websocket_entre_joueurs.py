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

asyncio.run(main())
