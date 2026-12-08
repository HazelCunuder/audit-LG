"""PoC COU-04 : chaque changement d'état renvoie TOUT l'historique au navigateur.

Cause : GameSession.publish (game/session.py:197-213) envoie snapshot() complet, qui contient
tout le salon principal (et le salon des loups), à chaque changement détecté par un thread qui
sérialise l'état 4 fois par seconde (_watch, l.192-195). Le volume croît avec le carré de la
longueur de la partie.

Partie simulée à l'échelle 1/10 : appel d'IA 0,3 s (au lieu d'environ 3 s), débat 18 s (au lieu
de 180 s), délai de l'humain 8 s (au lieu de 75 s) ; l'humain ne répond jamais.
"""
import os
import sys

os.environ.update(FAKE_AI="1", FAKE_AI_DELAY_S="0.3", DEBATE_DURATION_S="18",
                  HUMAN_TIMEOUT_S="8", PHASE_PAUSE_S="0.25")
import _setup  # noqa: F401,E402
import asyncio  # noqa: E402
import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import game.session as gs  # noqa: E402

envois = []


class CoucheEspion:
    async def group_send(self, group, message):
        envois.append(len(json.dumps({"type": "state", "payload": message["payload"]})))


gs.get_channel_layer = lambda: CoucheEspion()
loop = asyncio.new_event_loop()
threading.Thread(target=loop.run_forever, daemon=True).start()
gs.session.loop = loop

gs.session.start("audit", "Alice")
debut = time.time()
while gs.session.running and time.time() - debut < 600:
    time.sleep(0.5)
time.sleep(0.5)

st = gs.session.engine.state
utile = sum(len(json.dumps(e)) for e in st.main_room_log + st.wolf_room_log)
total = sum(envois)
print(f"Partie terminée : {gs.session.engine.state.winner}, {st.cycle} cycle(s), "
      f"{len(st.main_room_log)} lignes de chat, durée simulée {time.time() - debut:.0f} s")
print(f"Messages WebSocket envoyés : {len(envois)}")
print(f"Volume total envoyé : {total / 1024:.0f} Ko ; plus gros message : {max(envois) / 1024:.1f} Ko")
print(f"Contenu réellement nouveau (toutes les lignes de chat) : {utile / 1024:.1f} Ko "
      f"-> {total / max(utile, 1):.0f} fois plus envoyé que nécessaire")
