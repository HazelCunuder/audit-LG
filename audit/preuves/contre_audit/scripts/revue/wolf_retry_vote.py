"""FON-02 : au vote, un message de loup jugé « fuyant » déclenche un 2e appel ; si ce 2e appel
échoue, le vote valide du 1er appel est perdu (vote attribué d'office)."""
import os, sys, json, random
sys.path.insert(0, os.getcwd())
from agents.client import LLMProviderError
from agents.provider import AIActionProvider
from engine.engine import GameEngine
from engine.models import Role, Phase, ActionType
from engine.context import build_context

eng = GameEngine(rng=random.Random(3)); eng.start("Joueur", Role.VILLAGEOIS)
st = eng.state; st.phase = Phase.JOUR_VOTE
wolf = next(p for p in st.players.values() if p.role == Role.LOUP and not p.is_human)

class Client:
    calls = 0
    def complete(self, system_prompt, user_content):
        Client.calls += 1
        if Client.calls == 1:
            return json.dumps({"message": "Cette nuit on a choisi de viser Joueur, votons.",
                               "action": {"type": "day_vote", "target": "human"}})
        raise LLMProviderError("quota")

ia = {pid: p for pid, p in st.players.items() if not p.is_human}
prov = AIActionProvider(Client(), {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                        {k: p.personality for k, p in ia.items()})
ctx = build_context(st, wolf, [ActionType.DAY_VOTE.value])
print("réponse du loup au vote :", prov.get_action(wolf.id, ctx), "| appels LLM :", Client.calls)
