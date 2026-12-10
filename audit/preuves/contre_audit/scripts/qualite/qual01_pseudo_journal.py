"""Contre-audit QUAL-01 : le pseudo du joueur humain arrive-t-il dans les journaux ?
Cas FON-03 : une IA vote contre « Camille » (pseudo de l'humain) au lieu de « human ».
Lancer depuis la racine du dépôt."""
import io
import logging
import os
import sys

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "tests", "agents"))
buf = io.StringIO()
logging.basicConfig(level=logging.INFO, stream=buf, format="%(levelname)s %(name)s %(message)s")

from agents.provider import AIActionProvider  # noqa: E402
from engine.models import Role  # noqa: E402


class FakeClient:
    def __init__(self, reply):
        self.reply = reply

    def complete(self, system_prompt, user_content):
        return self.reply


players = [{"id": "human", "pseudo": "JeanDupont"}, {"id": "ia_1", "pseudo": "Fatima"}, {"id": "ia_2", "pseudo": "Sarah"}]
reply = '{"message": null, "action": {"type": "day_vote", "target": "JeanDupont"}}'
provider = AIActionProvider(FakeClient(reply), {"ia_1": "Fatima"}, {"ia_1": Role.VILLAGEOIS}, {"ia_1": "stratege"})
ctx = {"phase": "jour_vote", "alive_players": players, "main_room_log": [], "self_role": "villageois",
       "legal_action_types": ["day_vote"]}
print("action :", provider.get_action("ia_1", ctx)["action"])
print("journal :", buf.getvalue().strip())
print("pseudo humain dans le journal :", "JeanDupont" in buf.getvalue())
