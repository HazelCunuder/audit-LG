"""Contre-audit COUT-01/COUT-02/COUT-05 : partie complète par la VRAIE chaîne de production
(build_ai_provider -> KillSwitchProvider -> AIActionProvider -> MonitoredClient -> BudgetedClient
-> TurnDeadlineClient -> GroqClient), avec une fausse session HTTP (aucun appel réseau).

Usage : python pire_partie.py [usage|sans_usage] [graines] [budget]
Comportement du faux LLM « pire cas » : chaque IA parle à chaque tour (message long),
vote invalide deux fois (et, loup, fuite dans son message de vote), loups jamais d'accord.
"""
import json
import os
import random
import sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
os.environ["GROQ_API_KEY"] = "cle-factice"
os.environ.pop("OPENROUTER_API_KEY", None)
import django  # noqa: E402

django.setup()

import agents.client as client_mod  # noqa: E402
import monitoring.killswitch as ks  # noqa: E402
from engine.engine import GameEngine  # noqa: E402
from game.providers import AIHealth, build_ai_provider  # noqa: E402

MODE = sys.argv[1] if len(sys.argv) > 1 else "usage"
SEEDS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
BUDGET = int(sys.argv[3]) if len(sys.argv) > 3 else None
ks.ai_calls_enabled = lambda now=None: True  # pas de base : coupe-circuit « allumé »

LONG = ("Je ne suis pas convaincu par ce que j'entends depuis ce matin, et je trouve que certains "
        "se cachent derrière des phrases creuses. ") * 6


class Resp:
    def __init__(self, body):
        self.status_code, self._body, self.headers = 200, body, {}

    def json(self):
        return self._body


class FakeSession:
    posts = 0
    prompt_chars = 0

    def post(self, url, json, headers, timeout):  # noqa: A002
        FakeSession.posts += 1
        user = json["messages"][1]["content"]
        FakeSession.prompt_chars += len(json["messages"][0]["content"]) + len(user)
        ids = [x.split(" (")[0] for x in user.split("Joueurs vivants : ")[1].split("\n")[0].rstrip(".").split(", ")]
        if '"night_kill_target"' in user:
            # chaque loup propose une cible différente : jamais d'accord
            action = {"type": "night_kill_target", "target": random.choice(ids)}
            msg = "On prend qui ?"
        elif '"day_vote"' in user:
            action = {"type": "day_vote", "target": "personne"}  # invalide -> relance
            msg = "Cette nuit dans l'antre, nous avons choisi notre victime." if "Tes alliés loups" in user else None
        elif '"witch_heal"' in user or '"witch_poison"' in user:
            action, msg = None, None
        else:
            action, msg = None, LONG
        content = __import__("json").dumps({"message": msg, "action": action}, ensure_ascii=False)
        body = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "model": json["model"]}
        if MODE == "usage":
            pt = (len(json["messages"][0]["content"]) + len(user)) // 4
            body["usage"] = {"prompt_tokens": pt, "completion_tokens": 120, "total_tokens": pt + 120}
        return Resp(body)


client_mod._SHARED_SESSION = FakeSession()


class Router:
    def __init__(self, engine, ai):
        self.engine, self.ai = engine, ai

    def get_action(self, pid, ctx):
        if self.engine.state.players[pid].is_human:
            others = [p["id"] for p in ctx["alive_players"] if p["id"] != pid]
            legal = ctx["legal_action_types"]
            if "day_vote" in legal:
                return {"message": None, "action": {"type": "day_vote", "target": others[0]}}
            if "night_kill_target" in legal:
                return {"message": None, "action": None}
            return {"message": "J'écoute.", "action": None}
        return self.ai.get_action(pid, ctx)


rows = []
for seed in range(SEEDS):
    random.seed(seed)
    FakeSession.posts = 0
    engine = GameEngine(rng=random.Random(seed))
    state = engine.start("Camille")
    health = AIHealth()
    ai = build_ai_provider(state, fake=False, health=health, token_budget=BUDGET)
    budget = ai.ai._client._client.budget  # KillSwitch -> AIActionProvider -> Monitored -> Budgeted
    engine.play(Router(engine, ai))
    rows.append((FakeSession.posts, state.cycle, budget.used, health.budget_exhausted))

calls = [r[0] for r in rows]
print(f"mode={MODE} budget={BUDGET or client_mod.DEFAULT_TOKEN_BUDGET} parties={SEEDS}")
print(f"requêtes HTTP par partie : moyenne {sum(calls)/len(calls):.0f}, min {min(calls)}, max {max(calls)}")
print(f"manches jouées : max {max(r[1] for r in rows)} ; jetons comptés par le budget : max {max(r[2] for r in rows)}"
      f" ; budget épuisé dans {sum(r[3] for r in rows)}/{SEEDS} parties")
