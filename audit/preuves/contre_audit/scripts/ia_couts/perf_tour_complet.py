"""Contre-audit PERF-01 : durée d'un TOUR d'IA complet (get_action + relances du moteur),
horloge simulée, chaîne de production (MonitoredClient -> BudgetedClient -> TurnDeadlineClient).

Le faux fournisseur répond toujours, mais lentement (19,5 s, juste sous l'échéance) :
le disjoncteur ne s'ouvre jamais (aucun échec). Loup : son vote est valide mais son message
contient une fuite (relance anti-fuite FON-02) ; villageois : vote invalide (relance FON-03).
"""
import json
import os
import random
import sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
import django  # noqa: E402

django.setup()

from agents.client import BudgetedClient, TokenBudget, TurnDeadlineClient  # noqa: E402
from agents.provider import AIActionProvider  # noqa: E402
from engine import day  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from engine.roster import new_game  # noqa: E402
from game.providers import AIHealth, MonitoredClient  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


clock = Clock()
LATENCY = 19.5


class SlowInner:
    calls = 0

    def complete(self, system_prompt, user_content, deadline=None):
        SlowInner.calls += 1
        clock.now += min(LATENCY, deadline - clock.now)
        wolf = "Tes alliés loups" in user_content
        ids = [x.split(" (")[0] for x in user_content.split("Joueurs vivants : ")[1].split("\n")[0].rstrip(".").split(", ")]
        if wolf:
            target = "personne" if os.environ.get("WORST") else next(i for i in ids if i == "human")
            return json.dumps({"message": "Cette nuit dans l'antre, nous avons choisi notre victime.",
                               "action": {"type": "day_vote", "target": target}})
        return json.dumps({"message": None, "action": {"type": "day_vote", "target": "personne"}})


state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
state.phase = Phase.JOUR_VOTE
ia = {k: p for k, p in state.players.items() if not p.is_human}
chain = MonitoredClient(BudgetedClient(TurnDeadlineClient(SlowInner(), clock=clock), TokenBudget()), AIHealth(), clock=clock)
ai = AIActionProvider(chain, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                      {k: p.personality for k, p in ia.items()})
ai.set_player_name("human", "Camille")

per_player = {}


class Router:
    def get_action(self, pid, ctx):
        start = clock.now
        if pid == "human":
            r = {"message": None, "action": {"type": "day_vote", "target": "ia_1"}}
        else:
            r = ai.get_action(pid, ctx)
        per_player[pid] = per_player.get(pid, 0) + clock.now - start
        return r


votes, fallback = day.collect_votes(state, Router(), rng=random.Random(0))
for pid, dur in per_player.items():
    p = state.players[pid]
    print(f"   {p.pseudo:9s} ({p.role.value:9s}) : {dur:5.1f} s pour son vote")
print(f"Phase de vote, IA lentes mais joignables : {clock.now:.0f} s, {SlowInner.calls} appels LLM ; "
      f"plus long tour d'un joueur : {max(per_player.values()):.0f} s (objectif PERF-01 : 20 s par tour, toutes tentatives comprises)")
print(f"votes par défaut : {len(fallback)} ; vote du loup : "
      + ", ".join(f"{state.players[v].pseudo}->{state.players[t].pseudo}" for v, t in votes.items() if state.players[v].role == Role.LOUP))
