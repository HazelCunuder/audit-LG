# Lancer depuis la racine du dépôt : python audit/preuves/scripts/cout01_debat_sans_plafond.py  (COUT-01)
"""Simulation (aucun appel réel) : nombre d'appels et de jetons d'UN débat de jour
de 180 s quand l'humain est mort, avec la latence Groq mesurée en réel (~0,6 s/appel)."""
import os, sys, json, random
sys.path.insert(0, os.getcwd())
from engine.roster import new_game
from engine.models import Phase
from engine import day
from agents.provider import AIActionProvider
clock = [0.0]
class Stub:
    calls = []
    def complete(self, s, u):
        clock[0] += 0.6; Stub.calls.append((len(s) + len(u)) // 4)
        return json.dumps({"message": "Je reste méfiant envers ceux qui se taisent, on devrait voter vite.", "action": None})
st = new_game("Camille", rng=random.Random(3)); st.players["human"].alive = False; st.phase = Phase.JOUR_DEBAT; st.cycle = 2
ia = {k: p for k, p in st.players.items() if not p.is_human}
prov = AIActionProvider(Stub(), {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
day.run_debate_round_robin(st, prov, is_time_up=lambda: clock[0] >= 180)
c = Stub.calls
print(f"[COUT] débat 180 s, humain mort : {len(c)} appels, prompt 1er={c[0]} / dernier={c[-1]} jetons, total entrée ~{sum(c):,} jetons")
print(f"[COUT] limite Groq ~8 000 jetons/min/modèle => ce débat demande ~{sum(c)/3:,.0f} jetons/min")
