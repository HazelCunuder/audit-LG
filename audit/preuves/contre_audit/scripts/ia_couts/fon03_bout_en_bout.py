"""Contre-audit FON-03 : vote par le vrai adaptateur (pseudo -> id, relance avec raison)."""
import json, os, random, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
from agents.provider import AIActionProvider
from engine import day
from engine.models import Phase, Role
from engine.roster import new_game

def run(answer):
    st = new_game("Camille", rng=random.Random(2), human_role=Role.VILLAGEOIS); st.phase = Phase.JOUR_VOTE
    ia = {k: p for k, p in st.players.items() if not p.is_human}
    sarah = next(k for k, p in st.players.items() if p.pseudo == "Sarah")
    other = next(k for k in ia if k != sarah)
    calls = []
    class LLM:
        def complete(self, s, u):
            retry = "n'a pas été retenue" in u
            calls.append(retry)
            me = next(l for l in u.splitlines() if "(toi)" in l) if False else None
            return json.dumps({"message": None, "action": {"type": "day_vote", "target": answer(retry, sarah, other)}})
    ai = AIActionProvider(LLM(), {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
    ai.set_player_name("human", "Camille")
    class R:
        def get_action(self, pid, ctx):
            if pid == "human": return {"message": None, "action": {"type": "day_vote", "target": sarah}}
            return ai.get_action(pid, ctx)
    votes, fb = day.collect_votes(st, R(), rng=random.Random(0))
    return len(calls), sum(calls), len(fb)

for nom, f in {
    "« Sarah » (pseudo)": lambda retry, s, o: "Sarah",
    "« ia_X (Sarah) »": lambda retry, s, o: f"{s} (Sarah)",
    "« Je vote Sarah » puis id à la relance": lambda retry, s, o: s if retry else "Je vote Sarah",
    "« personne » deux fois": lambda retry, s, o: "personne",
}.items():
    n, r, fb = run(f)
    print(f"{nom:42s}: {n} appels LLM (dont {r} relances avec raison), votes par défaut = {fb}")
