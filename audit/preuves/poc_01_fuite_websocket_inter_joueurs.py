"""PoC SEC-01 : un WebSocket resté ouvert reçoit la partie d'un AUTRE joueur et peut y jouer.

Scénario réel : Alice joue dans l'onglet 1, clique « Abandonner » dans l'onglet 2
(POST /abandonner/). Son WebSocket de l'onglet 1 reste dans le groupe global
"game". Bob lance une partie : Alice reçoit l'état de Bob (son rôle, le salon
des loups) et peut répondre à sa place. Cause : game/consumers.py ne vérifie
le propriétaire qu'à la connexion, pas dans game_state()/receive_json(), et
abandon() ne ferme pas les sockets.
"""
import _setup  # noqa: F401
import asyncio

from channels.testing import WebsocketCommunicator

from engine.models import Role
from game.consumers import GameConsumer
from game.session import session


async def ws_for(key):
    com = WebsocketCommunicator(GameConsumer.as_asgi(), "/ws/game/")
    com.scope["session"] = {"player_key": key}
    ok, _ = await com.connect()
    assert ok
    await com.receive_json_from()  # état initial
    return com


async def main():
    session.start("cle-alice", "Alice")
    alice = await ws_for("cle-alice")
    session.abandon()  # « Abandonner » depuis un autre onglet : le socket d'Alice reste ouvert

    session.start("cle-bob", "Bob", Role.LOUP)
    bob = await ws_for("cle-bob")

    # Alice attend un état diffusé... qui concerne la partie de Bob.
    while True:
        msg = await alice.receive_json_from(timeout=5)
        p = msg["payload"]
        if p.get("active") and p.get("pending"):
            break
    print(f"[ALICE reçoit] joueur = {p['me']['pseudo']!r}, rôle = {p['me']['role_label']!r}, "
          f"alliés loups = {p['wolf_mates']}")
    print(f"[ALICE reçoit] salon des loups de Bob : {[e['text'] for e in p['wolf_log']]}")

    target = p["pending"]["targets"][0]["id"]
    target_name = p["pending"]["targets"][0]["pseudo"]
    await alice.send_json_to({"type": "answer", "request_id": p["pending"]["id"], "target": target})
    await asyncio.sleep(0.3)
    log = [e["text"] for e in session.engine.state.wolf_room_log]
    joue = [t for t in log if t.startswith("Bob propose")]
    print(f"[ALICE envoie] cible = {target_name!r} pour la demande {p['pending']['id'][:8]}…")
    print(f"[ÉTAT DE LA PARTIE DE BOB] {joue!r}  <- action jouée par Alice au nom de Bob")
    session.abandon()
    await alice.disconnect()
    await bob.disconnect()


asyncio.run(main())
