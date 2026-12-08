# Lancer depuis la racine du dépôt : python audit/preuves/p05_cout_partie_simulee.py
"""Mesure : taille des prompts envoyés au LLM au fil d'une partie (client simulé,
pas de vraie API). Approximation 1 jeton ~ 4 caractères (français)."""
import os, sys, json, random, itertools
sys.path.insert(0, os.getcwd())
from engine.engine import GameEngine
from game.providers import RouterProvider
from agents.provider import AIActionProvider
import threading

class StubClient:
    def __init__(s): s.calls = []; s.rng = random.Random(1)
    def complete(s, system, user):
        s.calls.append((len(system), len(user)))
        # réponse type d'un agent : ~2 phrases, et une cible si on la demande
        ids = [l for l in user.split("Joueurs vivants : ")[1].split("\n")[0].split(", ")]
        tgt = s.rng.choice(ids).split(" ")[0]
        legal = user.split("Actions autorisées : ")[1].split("]")[0]
        act = None
        for a in ("night_kill_target", "day_vote", "witch_poison"):
            if a in legal: act = {"type": a, "target": tgt}
        return json.dumps({"message": "Je trouve que certains ici restent bien silencieux, ça m'inquiète un peu. Qui veut commencer ?", "action": act})

class AutoHuman:  # l'humain passe toujours
    pending = None
    def ask(self, key, pending): return None

eng = GameEngine(debate_duration_s=180, rng=random.Random(4))
st = eng.start("Camille")
client = StubClient()
ia = {pid: p for pid, p in st.players.items() if not p.is_human}
ai = AIActionProvider(client, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
ai._player_names["human"] = "Camille"
prov = RouterProvider(eng, ai, AutoHuman(), threading.Event())
per_cycle = []
for cycle in range(1, 8):
    n0 = len(client.calls)
    eng.run_night_cycle(prov)
    if eng.check_and_set_winner(): per_cycle.append((cycle, client.calls[n0:])); break
    turns = itertools.count()
    eng.run_day_cycle(prov, is_time_up=lambda: next(turns) >= 15)  # ~15 tours de parole ≈ débat de 180 s
    per_cycle.append((cycle, client.calls[n0:]))
    if eng.check_and_set_winner(): break
    st.cycle += 1
tot = 0
for c, calls in per_cycle:
    toks = sum(a + b for a, b in calls) // 4; tot += toks
    print(f"[COUT] manche {c}: {len(calls):3} appels, ~{toks:6} jetons d'entrée, prompt moyen ~{toks//max(1,len(calls))} jetons, dernier prompt ~{sum(calls[-1])//4 if calls else 0}")
print(f"[COUT] total partie : {sum(len(c) for _, c in per_cycle)} appels, ~{tot} jetons d'entrée (hors réponses), vainqueur={st.winner}")
print(f"[COUT] prompt système seul ~{client.calls[0][0]//4} jetons, renvoyé à chaque appel")
