"""Contre-audit SEC-01 : variantes de l'attaque (partie terminée et non abandonnée,
reconnexion, réponse envoyée aussitôt, non-régression du propriétaire)."""
import asyncio, sys, time
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
setup(HUMAN_TIMEOUT_S="1", DEBATE_DURATION_S="1", FAKE_AI_DELAY_S="0", PHASE_PAUSE_S="0", IDLE_ABANDON_S="30")
from django.conf import settings
settings.MAX_HUMAN_TIMEOUTS = 0; settings.HUMAN_TIMEOUT_S = 0.05; settings.DEBATE_DURATION_S = 0.3
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import Client
from config.asgi import application
from game.session import session

def ws_for(client):
    cookie = client.cookies["sessionid"].value
    return WebsocketCommunicator(application, "/ws/game/", headers=[(b"origin", b"http://testserver"), (b"cookie", f"sessionid={cookie}".encode())])

async def drain(ws, seconds):
    got = []
    end = time.time() + seconds
    while time.time() < end:
        if await ws.receive_nothing(timeout=0.1, interval=0.02):
            if ws.future.done():
                got.append({"type": "app-terminated"}); break
            continue
        out = await ws.receive_output(timeout=1)
        got.append(out)
        if out["type"] == "websocket.close":
            break
    return got

async def main():
    alice, bob = Client(), Client()
    await sync_to_async(alice.post)("/nouvelle-partie/", {"pseudo": "Alice", "role": "villageois"})
    wa = ws_for(alice); print("V0 Alice connectée:", (await wa.connect())[0]); await wa.receive_json_from()
    for _ in range(300):
        if not session.running: break
        await asyncio.sleep(0.1)
    print("V1 partie d'Alice terminée sans abandon : running=", session.running, "finished=", session.finished)
    await drain(wa, 0.5)
    r = await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"})
    print("   Bob lance sa partie ->", r["Location"])
    # V3 : Alice répond tout de suite, avec l'identifiant de demande de Bob (oracle), avant tout message du serveur
    for _ in range(50):
        if session.human and session.human.pending: break
        await asyncio.sleep(0.02)
    pend = session.human.pending
    if pend:
        tgt = (pend.get("targets") or [{}])[0].get("id")
        await wa.send_json_to({"type": "answer", "request_id": pend["id"], "target": tgt, "message": "ALICE-INJECTE"})
    msgs = await drain(wa, 2)
    leaked = [m for m in msgs if m["type"] == "websocket.send" and "Bob" in m.get("text", "")]
    closes = [m for m in msgs if m["type"] == "websocket.close"]
    print("V1/V3 trames reçues par Alice:", len(msgs), "dont contenant 'Bob':", len(leaked), "fermeture:", closes[:1])
    injected = any("ALICE-INJECTE" in (e.get("text") or "") for e in session.engine.state.main_room_log + session.engine.state.wolf_room_log)
    print("V3 réponse d'Alice prise en compte dans la partie de Bob:", injected, "| demande de Bob toujours en attente:", bool(session.human.pending))
    # V2 : nouvel onglet d'Alice
    wa2 = ws_for(alice); ok, code = await wa2.connect(); print("V2 nouvel onglet d'Alice -> accepté:", ok, "code:", code)
    # V4 : Bob
    wb = ws_for(bob); ok, _ = await wb.connect(); st = await wb.receive_json_from()
    print("V4 Bob connecté:", ok, "état reçu (me.pseudo):", st["payload"].get("me", {}).get("pseudo"))
    # V5 : Bob relance sa propre partie : son onglet est fermé puis il peut se reconnecter
    await sync_to_async(bob.post)("/nouvelle-partie/", {"pseudo": "Bob", "role": "loup"})
    m = await drain(wb, 1.5); print("V5 ancien onglet de Bob après relance : fermé =", any(x["type"] == "websocket.close" for x in m))
    wb2 = ws_for(bob); ok, _ = await wb2.connect(); print("V5 Bob se reconnecte à sa nouvelle partie:", ok)
    session.abandon()

asyncio.run(main())
