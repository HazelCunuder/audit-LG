import os, sys, random
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test")
import django; django.setup()
from engine.engine import GameEngine
from engine.models import Role, Phase
e = GameEngine(rng=random.Random(0)); st = e.start("H", Role.VILLAGEOIS)
for p in st.players.values(): p.alive = False
print("[FON-10] tous morts :", e.check_and_set_winner(), "|", st.main_room_log[-1]["text"])
e = GameEngine(rng=random.Random(0)); st = e.start("H", Role.LOUP)
keep = {"human", next(p.id for p in st.players.values() if p.role == Role.VILLAGEOIS)}
for p in st.players.values(): p.alive = p.id in keep
class P:
    def get_action(self, pid, ctx): raise AssertionError("appel inattendu")
st.phase = Phase.NUIT_SORCIERE
print("[FON-10] 1 contre 1 :", e.check_and_set_winner(), "| jour :", e.run_day_cycle(P()), "| phase affichée :", st.phase.value, "|", st.main_room_log[-1]["text"][:60])
