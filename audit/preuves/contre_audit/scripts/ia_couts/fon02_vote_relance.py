"""Contre-audit FON-02 x coûts : relance anti-fuite pendant le VOTE, dont le message n'est jamais publié."""
import json, os, random, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
from agents.client import LLMProviderError
from agents.provider import AIActionProvider
from engine import day
from engine.models import Phase, Role
from engine.roster import new_game

st = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
st.phase = Phase.JOUR_VOTE
wolf = next(p for p in st.players.values() if p.role == Role.LOUP)
ia = {k: p for k, p in st.players.items() if not p.is_human}

class LLM:
    def __init__(self, fail_second): self.calls, self.fail_second = 0, fail_second
    def complete(self, s, u):
        self.calls += 1
        if self.fail_second and self.calls == 2:
            raise LLMProviderError("panne simulée")
        return json.dumps({"message": "Cette nuit dans l'antre, nous avons choisi notre victime.",
                           "action": {"type": "day_vote", "target": "human"}})

for fail in (False, True):
    llm = LLM(fail)
    ai = AIActionProvider(llm, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                          {k: p.personality for k, p in ia.items()})
    ai.set_player_name("human", "Camille")
    log_before = len(st.main_room_log)
    class Only:
        def get_action(self, pid, ctx):
            if pid == wolf.id: return ai.get_action(pid, ctx)
            return {"message": None, "action": {"type": "day_vote", "target": wolf.id if pid != wolf.id else "human"}}
    votes, fb = day.collect_votes(st, Only(), rng=random.Random(0))
    print(f"relance en panne={fail}: appels LLM pour le vote du loup {wolf.pseudo} = {llm.calls} ; "
          f"vote retenu = {st.players[votes[wolf.id]].pseudo} ; vote par défaut = {wolf.id in fb} ; "
          f"messages publiés pendant le vote = {len(st.main_room_log) - log_before}")
