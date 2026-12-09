"""COUT-01 / COUT-03 — Mesure de référence (« avant ») du coût en jetons d'une partie.

On joue des parties complètes avec le VRAI adaptateur d'agents
(agents/provider.py : prompts système, mise en forme du contexte, historique)
mais un faux LLM local qui renvoie des réponses valides de longueur réaliste
(2 à 4 phrases, ~250 caractères, consigne des personnalités). Les prompts
réellement construits sont tokenisés avec tiktoken (o200k_base, encodage des
modèles gpt-oss : approximation à ±10 % pour les autres modèles).

Le débat est borné en temps (180 s) : on modélise une latence moyenne par
appel IA (paramètre AI_LATENCY_S) et un temps de réponse humain (HUMAN_TURN_S).
Usage : python audit/preuves/scripts/cout_mesure_partie.py [graines] [latence_ia_s]
"""
import json
import random
import statistics
import sys

from _commun import setup

setup()

import tiktoken  # noqa: E402

from agents.provider import AIActionProvider  # noqa: E402
from engine.engine import GameEngine  # noqa: E402

ENC = tiktoken.get_encoding("o200k_base")
SEEDS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
AI_LATENCY_S = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0
HUMAN_TURN_S = 20.0
DEBATE_S = 180.0
PHRASE = ("Je reste prudent, mais le vote d'hier me paraît bizarre : pourquoi avoir suivi si vite ? "
          "J'aimerais entendre ceux qui se taisent depuis le début avant de décider quoi que ce soit. ")


class RecordingLLM:
    def __init__(self, rng):
        self.rng, self.calls = rng, []

    def complete(self, system_prompt, user_content):
        self.calls.append((len(ENC.encode(system_prompt)), len(ENC.encode(user_content))))
        ids = [l.split(" (")[0] for l in user_content.split("Joueurs vivants : ")[1].split("\n")[0].rstrip(".").split(", ")]
        # Ligne d'instructions du prompt (formulation de QUAL-13) : « Action possible ce
        # tour-ci, à indiquer dans "type" : "day_vote" (…). », absente s'il n'y a rien à jouer.
        marker = "Action possible ce tour-ci"
        legal = user_content.split(marker)[1].split(". IMPORTANT")[0] if marker in user_content else ""
        action = None
        for t in ("night_kill_target", "witch_poison", "witch_heal", "day_vote"):
            if t in legal:
                action = {"type": t, "target": self.rng.choice(ids)}
        message = PHRASE[: self.rng.randint(150, 260)] if "jour_debat" in user_content or "débat" in user_content else None
        return json.dumps({"message": message, "action": action}, ensure_ascii=False)


class Clock:
    t = 0.0


class Router:
    def __init__(self, engine, ai):
        self.engine, self.ai = engine, ai

    def get_action(self, pid, ctx):
        if self.engine.state.players[pid].is_human:
            Clock.t += HUMAN_TURN_S if ctx["phase"] == "jour_debat" else 0
            others = [p["id"] for p in ctx["alive_players"] if p["id"] != pid]
            legal = ctx["legal_action_types"]
            if "day_vote" in legal:
                return {"message": None, "action": {"type": "day_vote", "target": others[0]}}
            return {"message": "Je n'ai pas d'avis pour l'instant, j'écoute.", "action": None}
        Clock.t += AI_LATENCY_S
        return self.ai.get_action(pid, ctx)


def play(seed):
    rng = random.Random(seed)
    engine = GameEngine(rng=rng)
    state = engine.start("Camille")
    llm = RecordingLLM(rng)
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    ai = AIActionProvider(llm, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                          {k: p.personality for k, p in ia.items()})
    ai._player_names["human"] = "Camille"
    router = Router(engine, ai)
    per_cycle = []
    while engine.check_and_set_winner() is None and state.cycle <= 10:
        before = len(llm.calls)
        engine.run_night_cycle(router)
        if engine.check_and_set_winner() is None:
            Clock.t = 0.0
            engine.run_day_cycle(router, is_time_up=lambda: Clock.t >= DEBATE_S)
        per_cycle.append(llm.calls[before:])
        state.cycle += 1
    return llm.calls, per_cycle


all_calls, cycles_tok, sys_share = [], {}, []
for seed in range(SEEDS):
    calls, per_cycle = play(seed)
    all_calls.append(calls)
    for i, cyc in enumerate(per_cycle, start=1):
        cycles_tok.setdefault(i, []).append((len(cyc), sum(s + u for s, u in cyc)))
    sys_share.append(sum(s for s, _ in calls) / max(1, sum(s + u for s, u in calls)))

def fmt(n):
    return f"{n:,.0f}".replace(",", " ")


n_calls = [len(c) for c in all_calls]
inputs = [sum(s + u for s, u in c) for c in all_calls]
per_call = [s + u for c in all_calls for s, u in c]
print(f"Parties simulées : {SEEDS} | latence IA modélisée : {AI_LATENCY_S}s | débat : {DEBATE_S:.0f}s")
print(f"Appels LLM par partie         : moyenne {statistics.mean(n_calls):.0f} (min {min(n_calls)}, max {max(n_calls)})")
print(f"Jetons d'ENTRÉE par partie    : moyenne {fmt(statistics.mean(inputs))} (min {fmt(min(inputs))}, max {fmt(max(inputs))})")
print(f"Jetons d'entrée par appel     : médiane {statistics.median(per_call):.0f}, max {max(per_call)}")
print(f"Part du prompt système (fixe) : {100 * statistics.mean(sys_share):.0f} % des jetons d'entrée")
print("Croissance par manche (moyenne appels / jetons d'entrée / jetons par appel) :")
for i in sorted(cycles_tok):
    rows = cycles_tok[i]
    c = statistics.mean(r[0] for r in rows)
    t = statistics.mean(r[1] for r in rows)
    print(f"   manche {i} ({len(rows):2d} parties) : {c:5.1f} appels, {fmt(t):>9} jetons, {fmt(t / max(c, 1)):>6} jetons/appel")

from agents.prompts import PERSONALITY_FRAGMENTS, assemble_system_prompt  # noqa: E402
from engine.models import Role  # noqa: E402

sizes = [len(ENC.encode(assemble_system_prompt("Ines", r, p))) for r in Role for p in PERSONALITY_FRAGMENTS]
print(f"Prompt système seul : {min(sizes)} à {max(sizes)} jetons, renvoyé intégralement à CHAQUE appel")
