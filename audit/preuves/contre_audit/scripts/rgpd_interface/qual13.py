import os, sys, random
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test")
import django; django.setup()
from engine.engine import GameEngine
from engine.context import build_context
from engine.models import Role, Phase
from agents.provider import AIActionProvider
e = GameEngine(rng=random.Random(1)); st = e.start("Camille", Role.VILLAGEOIS)
ia = {k: p for k, p in st.players.items() if not p.is_human}
prov = AIActionProvider(None, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
pid = next(iter(ia)); st.phase = Phase.JOUR_VOTE
u = prov._build_user_content(pid, build_context(st, st.get(pid), ["day_vote"]))
print([l for l in u.splitlines() if "ction" in l][0][:140])
st.phase = Phase.JOUR_DEBAT
u = prov._build_user_content(pid, build_context(st, st.get(pid), []))
print([l for l in u.splitlines() if "ction" in l][0][:100])
print("'[' dans les lignes d'action :", "['" in u)
