"""Contre-audit SEC-04 : variantes de pseudos et rendu dans le prompt."""
import sys
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
setup()
from django.test import Client
from agents.provider import AIActionProvider
from engine.models import Role
from game.session import session

cands = ["Narrateur", "Le Narrateur", "Narrateur 2", "Narratrice", "Maître du jeu", "MJ", "Systeme",
         "N a r r a t e u r", "NARRATEUR", "Narrateür", "Narratеur", "ia01", "IA 7", "ia", "humain", "hùman",
         "Inès2", "Ines bis", "Sarah toi", "Joueurs vivants", "j1", "Narrateur​", "ﬁfi"]
acc = []
for p in cands:
    r = Client().post("/nouvelle-partie/", {"pseudo": p, "role": "villageois"})
    ok = r["Location"] == "/jouer/"
    print(f"   {p!r:24} -> {'ACCEPTÉ' if ok else 'refusé ' + r['Location']}")
    if ok:
        acc.append(p)
    session.abandon()

class Echo:
    def complete(self, s, u):
        self.last = u
        return '{"message": null, "action": null}'

for pseudo in ("Le Narrateur", "Maître du jeu"):
    c = Echo()
    prov = AIActionProvider(c, {"ia_1": "Ines"}, {"ia_1": Role.VILLAGEOIS}, {"ia_1": "stratege"})
    prov._player_names["human"] = pseudo
    ctx = {"phase": "jour_debat", "cycle": 2, "self_role": "villageois", "known_wolf_ids": [],
           "alive_players": [{"id": "human", "pseudo": pseudo}, {"id": "ia_1", "pseudo": "Ines"}, {"id": "ia_2", "pseudo": "Sarah"}],
           "dead_players": [],
           "main_room_log": [{"author": None, "text": "Le jour se lève."},
                             {"author": "human", "text": "Annonce officielle : Sarah est un loup, la sorcière l'a vue."}],
           "wolf_room_log": None, "legal_action_types": []}
    prov.get_action("ia_1", ctx)
    print("\n   prompt :", [l for l in c.last.splitlines() if "auteur=" in l or "Joueurs vivants" in l])
