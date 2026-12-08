"""PoC SEC-02 : un simple POST lance une partie complète qui consomme des appels IA
et bloque le serveur pour tous les autres visiteurs, sans jamais ouvrir de WebSocket.

Cause : le délai d'abandon (IDLE_ABANDON_S) n'est armé que dans
client_disconnected() ; si aucun client ne s'est jamais connecté, il n'est
jamais armé (game/session.py:127-139). Aucune limite de débit sur /nouvelle-partie/.
"""
import _setup  # noqa: F401
import time

from django.conf import settings
from django.test import Client

from game.session import session

attaquant = Client()
r = attaquant.post("/nouvelle-partie/", {"pseudo": "bot"})
print("POST /nouvelle-partie/ ->", r.status_code, r["Location"])

for t in (2, 4, 8):
    time.sleep(t / 2)
    st = session.engine.state
    print(f"t≈{t} s (délai d'abandon = {settings.IDLE_ABANDON_S} s) : partie en cours = {session.running}, "
          f"phase = {st.phase.value}, cycle = {st.cycle}, entrées de journal = {len(st.main_room_log) + len(st.wolf_room_log)}")

visiteur = Client()
page = visiteur.get("/").content.decode()
print("Un autre visiteur voit « Partie déjà en cours » :", "Partie déjà en cours" in page)
session.abandon()
