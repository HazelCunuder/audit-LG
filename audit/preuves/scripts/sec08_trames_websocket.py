"""SEC-08 + contrôle d'origine (CORS) : messages WebSocket mal formés et origine étrangère.

1. Un message JSON qui n'est pas un objet ({...}) fait planter le consumer.
2. Une cible non hachable (liste) fait planter la validation.
3. Une connexion depuis un autre site (en-tête Origin étranger) est-elle refusée ? (CORS / CSWSH)
"""
from _commun import setup

setup(FAKE_AI_DELAY_S="0.01", PHASE_PAUSE_S="0.05", HUMAN_TIMEOUT_S="2", IDLE_ABANDON_S="1")
import asyncio
import time

from channels.testing import WebsocketCommunicator

from config.asgi import application
from engine.models import Role
from game.consumers import GameConsumer
from game.session import session


async def owner_ws():
    com = WebsocketCommunicator(GameConsumer.as_asgi(), "/ws/game/")
    com.scope["session"] = {"player_key": "cle"}
    await com.connect()
    await com.receive_json_from()
    return com


async def wait_pending():
    for _ in range(100):
        if session.human.pending:
            return session.human.pending
        await asyncio.sleep(0.05)


async def main():
    # 1. JSON valide mais pas un objet
    session.start("cle", "Testeur", Role.LOUP)
    com = await owner_ws()
    await com.send_to(text_data="[1, 2, 3]")
    try:
        out = await com.receive_output(timeout=2)
        print("[1] message '[1,2,3]' ->", out.get("type"), "(le consumer a levé une exception et le socket est fermé)" if out.get("type") == "websocket.close" else out)
    except Exception as exc:
        print("[1] message '[1,2,3]' -> exception non gérée dans le consumer :", type(exc).__name__, exc)
    session.abandon()

    # 2. cible non hachable : appel direct de la validation utilisée par le consumer
    from game.providers import build_response
    pending = {"kind": "vote", "targets": [{"id": "ia_1", "pseudo": "Ines"}]}
    try:
        build_response(pending, {"target": ["ia_1"]})
    except Exception as exc:
        print("[2] target=['ia_1'] -> exception non gérée :", type(exc).__name__, exc)

    # 3. origine étrangère, via l'application ASGI complète
    session.start("cle", "Testeur")
    for origin in (b"http://localhost:8000", b"https://site-malveillant.example"):
        com = WebsocketCommunicator(application, "/ws/game/", headers=[(b"origin", origin), (b"host", b"localhost:8000")])
        ok, code = await com.connect()
        why = "origine autorisée, refus ensuite car pas propriétaire" if code == 4403 else "refusée par AllowedHostsOriginValidator"
        print(f"[3] Origin {origin.decode():35} -> code {code} : {why}")
        await com.disconnect()
    session.abandon()


asyncio.run(main())
