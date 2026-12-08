# Lancer depuis la racine du dépôt : python audit/preuves/p04_entrees_websocket_malformees.py
import asyncio, os, sys
sys.path.insert(0, os.getcwd())
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", FAKE_AI="1", FAKE_AI_DELAY_S="0.01", PHASE_PAUSE_S="0.01")
import django; django.setup()
from django.contrib.sessions.backends.signed_cookies import SessionStore
from channels.testing import WebsocketCommunicator
from config.asgi import application
from game.session import session
from engine.models import Role
s = SessionStore(); s["player_key"] = "k"; s.save()
H = [(b"cookie", f"sessionid={s.session_key}".encode()), (b"origin", b"http://localhost")]
async def essai(label, raw):
    c = WebsocketCommunicator(application, "/ws/game/", headers=H)
    await c.connect(); await c.receive_json_from(timeout=2)
    # attendre une demande à l'humain
    pend = None
    for _ in range(50):
        pend = session.human.pending
        if pend: break
        await asyncio.sleep(0.1)
    raw = raw.replace("RID", pend["id"] if pend else "x")
    await c.send_to(text_data=raw)
    try:
        out = await c.receive_output(timeout=1)
        print(f"[WS] {label:34} -> {out.get('type')} {out.get('code', '')}")
    except Exception as e:
        print(f"[WS] {label:34} -> {type(e).__name__}: {e}"[:140])
    try: await c.disconnect()
    except Exception: pass
async def main():
    session.start("k", "Camille", Role.LOUP)
    await essai("tableau JSON au lieu d'objet", '[1,2]')
    await essai("cible = liste (non hachable)", '{"type":"answer","request_id":"RID","target":[1]}')
    await essai("texte non JSON", 'coucou')
    session.abandon()
asyncio.run(main())
