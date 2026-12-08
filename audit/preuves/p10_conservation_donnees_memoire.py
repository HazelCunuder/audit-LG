"""RGPD-02 — Pseudo et messages restent en mémoire après la fin de la partie,
contrairement à ce qu'annonce la page de confidentialité.

privacy.html:75 : « le plus simple pour effacer tes données [...] est de lancer
une nouvelle partie, de quitter la page ou de supprimer tes cookies ».
En réalité, seule une NOUVELLE partie (de n'importe qui) ou un redémarrage
efface l'état : quitter la page ou supprimer le cookie ne change rien.
"""
import time

from _bootstrap import setup, verdict

setup(IDLE_ABANDON_S=0.2)

from django.test import Client  # noqa: E402

from game.session import session  # noqa: E402

player = Client()
player.post("/nouvelle-partie/", {"pseudo": "Camille Durand", "role": "villageois"})
session.engine.state.main_room_log.append({"author": "human", "text": "J'habite rue des Lilas, à Lyon."})
session.client_connected()
session.client_disconnected()       # le joueur ferme l'onglet
player.cookies.clear()               # puis supprime ses cookies
time.sleep(1)                        # abandon automatique après IDLE_ABANDON_S
print("Partie abandonnée :", not session.running)
state = session.engine.state
verdict(state.players["human"].pseudo == "Camille Durand", "le pseudo est toujours en mémoire serveur")
verdict(any("rue des Lilas" in e["text"] for e in state.main_room_log), "les messages du joueur sont toujours en mémoire serveur")
print("   aucune purge programmée : ces données restent jusqu'à la prochaine partie ou au redémarrage")
