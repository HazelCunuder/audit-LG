"""Mesure COU-01 / COU-02 : volume de texte envoyé aux LLM sur une partie complète.

Partie simulée (graine fixe, IA scriptées), mais chaque appel passe par le vrai
AIActionProvider : on mesure exactement le texte qui partirait chez Groq/OpenRouter.
L'horloge est simulée : chaque appel « coûte » LATENCE_S secondes, le débat dure
DEBATE_DURATION_S (180 s par défaut), comme dans game/session.py.
Estimation jetons ≈ caractères / 4 (ordre de grandeur pour le français).
Usage : python poc_05_mesure_tokens.py [latence_s] [graine]
"""
import _setup  # noqa: F401
import json
import random
import statistics
import sys

from agents.provider import AIActionProvider
from engine.engine import GameEngine
from game.providers import FakeAIProvider

LATENCE_S = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 42
DEBATE_DURATION_S = 180
clock = {"t": 0.0}
calls = []


class MeasuringClient:
    def __init__(self):
        self.fake = FakeAIProvider(rng=random.Random(SEED), delay_s=0)
        self.current = None

    def complete(self, system_prompt, user_content):
        clock["t"] += LATENCE_S
        calls.append((self.current[1]["phase"], self.current[1]["cycle"], len(system_prompt), len(user_content)))
        return json.dumps(self.fake.get_action(*self.current))


class Measured(AIActionProvider):
    def get_action(self, player_id, context):
        self._client.current = (player_id, context)
        return super().get_action(player_id, context)


engine = GameEngine(rng=random.Random(SEED))
state = engine.start("Testeur")
names = {pid: p.pseudo for pid, p in state.players.items()}
roles = {pid: p.role for pid, p in state.players.items()}
pers = {pid: (p.personality or "stratege") for pid, p in state.players.items()}
provider = Measured(MeasuringClient(), names, roles, pers)

# Même boucle que GameSession._run, horloge simulée.
while engine.check_and_set_winner() is None and state.cycle <= 10:
    engine.run_night_cycle(provider)
    if engine.check_and_set_winner() is not None:
        break
    deadline = clock["t"] + DEBATE_DURATION_S
    engine.run_day_cycle(provider, is_time_up=lambda: clock["t"] >= deadline)
    if engine.check_and_set_winner() is not None:
        break
    state.cycle += 1

sys_chars = sum(c[2] for c in calls)
usr_chars = sum(c[3] for c in calls)
total = sys_chars + usr_chars
print(f"Latence simulée {LATENCE_S} s/appel, graine {SEED} -> vainqueur {state.winner.value}, "
      f"{state.cycle} cycle(s), {len(calls)} appels LLM")
print(f"Prompt système : {calls[0][2]} car. (~{calls[0][2] // 4} jetons), renvoyé à chaque appel")
print(f"Total d'entrée : {total} car. ≈ {total // 4} jetons ; prompt système répété = {100 * sys_chars // total} %")
for cycle in sorted({c[1] for c in calls}):
    sizes = [c[2] + c[3] for c in calls if c[1] == cycle]
    print(f"  cycle {cycle} : {len(sizes):3d} appels, prompt moyen {statistics.mean(sizes):6.0f} car., max {max(sizes)} car.")
