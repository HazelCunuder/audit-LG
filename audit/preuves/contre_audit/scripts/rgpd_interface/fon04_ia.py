"""FON-04 côté IA : un tour d'IA lent commencé juste avant la fin du débat le prolonge-t-il ?"""
import os, sys, random, time
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test")
import django; django.setup()
from engine.engine import GameEngine
from engine.models import Role, Phase
from engine import day
e = GameEngine(rng=random.Random(2)); st = e.start("H", Role.VILLAGEOIS)
st.players["human"].alive = False  # humain mort : seules les IA débattent
st.phase = Phase.JOUR_DEBAT
class SlowAI:  # tour d'IA de 2 s (un vrai tour peut durer jusqu'à TURN_DEADLINE_S = 20 s)
    def get_action(self, pid, ctx):
        time.sleep(2); return {"message": "…", "action": None}
t0 = time.monotonic(); deadline = t0 + 2.5
day.run_debate_round_robin(st, SlowAI(), lambda: time.monotonic() >= deadline)
print(f"débat annoncé : 2.5 s ; durée réelle : {time.monotonic()-t0:.1f} s")
