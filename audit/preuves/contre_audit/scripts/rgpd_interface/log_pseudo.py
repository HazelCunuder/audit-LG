"""RGPD-01 : les journaux de l'application contiennent-ils le pseudo du joueur ?"""
import json, logging, os, random, sys
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test", FAKE_AI="1")
import django; django.setup()
from engine.engine import GameEngine
from engine.context import build_context
from engine.models import Role
from agents.provider import AIActionProvider

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
engine = GameEngine(rng=random.Random(3)); state = engine.start("Camille Martin", Role.VILLAGEOIS)
ia = {pid: p for pid, p in state.players.items() if not p.is_human}

class Stub:
    def complete(self, s, u):
        return json.dumps({"message": None, "action": {"type": "day_vote", "target": "Camille Martin"}})
prov = AIActionProvider(Stub(), {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                        {k: p.personality for k, p in ia.items()})
voter = next(iter(ia))
state.phase = state.phase.__class__("jour_vote")
r = prov.get_action(voter, build_context(state, state.get(voter), ["day_vote"]))
print("réponse :", r)
