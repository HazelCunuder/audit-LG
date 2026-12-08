"""PoC SEC-06 : le filtre des pseudos réservés se contourne trivialement.

Le pseudo humain est inséré tel quel comme auteur des messages envoyés aux IA
(<message auteur="...">). Il ne doit pas pouvoir imiter le Narrateur, une IA
ou un identifiant interne (« ia_1 », « human »).
"""
import _setup  # noqa: F401

from django.test import Client

from game.session import session

for pseudo in ["Narrateur", "Narrateur.", "Narrateur (jeu)", "Nаrrateur",  # 'а' cyrillique
               "Ines", "Inès", "ia_1", "human"]:
    session.abandon()
    r = Client().post("/nouvelle-partie/", {"pseudo": pseudo})
    accepte = r["Location"].endswith("/jouer/")
    print(f"{pseudo!r:22} -> {'ACCEPTÉ' if accepte else 'refusé'}")
session.abandon()

# Conséquence de « ia_1 » : le remplacement id -> pseudo dans les messages IA
# (agents/provider.py:239-251) et la liste « human (ia_1), ia_1 (Ines) » deviennent ambigus.
from agents.provider import AIActionProvider

class _C:
    def complete(self, s, u):
        return '{"message": "Je soupçonne ia_1.", "action": null}'

prov = AIActionProvider(_C(), {"ia_1": "Ines"}, {"ia_1": __import__("engine.models").models.Role.VILLAGEOIS},
                        {"ia_1": "stratege"})
ctx = {"alive_players": [{"id": "human", "pseudo": "ia_1"}, {"id": "ia_1", "pseudo": "Ines"}],
       "phase": "jour_debat", "legal_action_types": []}
print("Roster envoyé au LLM :", prov._format_roster(ctx["alive_players"]))
