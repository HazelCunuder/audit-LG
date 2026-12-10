"""RGPD-07 : le pseudo du joueur n'apparaît jamais dans les journaux.

La page de confidentialité promet des journaux « sans pseudo, message ni adresse
IP ». Le pseudo est une donnée personnelle : les journaux partent chez
l'hébergeur et y sont conservés selon sa politique. FON-03 journalisait pourtant
la cible brute choisie par une IA, souvent le pseudo du joueur.
"""

import json
import logging
import random
import unicodedata

from agents.provider import AIActionProvider
from engine.engine import GameEngine
from engine.models import Role

PSEUDO = "Zoé Martinez"


def _plain(text: str) -> str:
    """Texte sans accents ni casse, pour repérer le pseudo sous toutes ses formes."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


class LLMCitingThePlayer:
    """Faux modèle qui écrit le pseudo du joueur partout où une IA peut le faire :
    messages de débat, cibles de vote et de nuit (au lieu de l'identifiant),
    aveu de loup, réponse entourée de texte."""

    def __init__(self):
        self.calls = 0

    def complete(self, system_prompt, user_content):
        self.calls += 1
        if '"day_vote"' in user_content:
            action = {"type": "day_vote", "target": PSEUDO}
        elif '"night_kill_target"' in user_content:
            action = {"type": "night_kill_target", "target": PSEUDO}
        elif '"witch_poison"' in user_content:
            action = {"type": "witch_poison", "target": f"ia_9 ({PSEUDO})"}  # cible incohérente : refusée
        else:
            action = None
        message = [
            f"Je soupçonne {PSEUDO}, son vote m'a surpris.",
            f"{PSEUDO} et moi sommes les loups, et alors ?",  # fuite : refusée et relancée
        ][self.calls % 2]
        answer = json.dumps({"message": message, "action": action}, ensure_ascii=False)
        return answer if self.calls % 3 else f"Voici ma réponse pour {PSEUDO} : {answer}"


class Table:
    """Aiguille chaque demande du moteur : l'humain passe, les IA passent par le vrai adaptateur."""

    def __init__(self, state, client):
        ia = {pid: p for pid, p in state.players.items() if not p.is_human}
        self.ai = AIActionProvider(client, {k: p.pseudo for k, p in ia.items()},
                                   {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
        self.ai.set_player_name("human", PSEUDO)
        self.state = state

    def get_action(self, player_id, context):
        if self.state.players[player_id].is_human:
            return None
        return self.ai.get_action(player_id, context)


def play_logged_game(caplog, human_role):
    engine = GameEngine(debate_duration_s=60, rng=random.Random(7))
    state = engine.start(PSEUDO, human_role)
    with caplog.at_level(logging.DEBUG):
        engine.play(Table(state, LLMCitingThePlayer()))
    return caplog.records


def test_player_pseudo_never_reaches_the_logs(caplog):
    records = []
    for role in (Role.VILLAGEOIS, Role.LOUP, Role.SORCIERE):
        caplog.clear()
        records += play_logged_game(caplog, role)
    # Le scénario passe bien par les chemins qui journalisent (sinon le test ne prouve rien).
    messages = [r.getMessage() for r in records]
    assert any("ramenée à l'identifiant" in m for m in messages)
    assert any("révélait le salon des loups" in m for m in messages)
    assert any("extraite d'un texte non conforme" in m for m in messages)
    # Toutes les formes du pseudo, y compris normalisées (sans accent ni casse), comme
    # celles que manipule la conversion des cibles (_bare).
    leaking = [m for m in messages if any(part in _plain(m) for part in ("zoe", "martinez"))]
    assert leaking == []


def test_resolved_target_log_says_how_without_quoting_the_model(caplog):
    client = LLMCitingThePlayer()
    provider = AIActionProvider(client, {"ia_1": "Ines"}, {"ia_1": Role.VILLAGEOIS}, {"ia_1": "stratege"})
    provider.set_player_name("human", PSEUDO)
    context = {"phase": "jour_vote", "cycle": 1, "self_role": "villageois",
               "alive_players": [{"id": "ia_1", "pseudo": "Ines"}, {"id": "human", "pseudo": PSEUDO}],
               "main_room_log": [], "legal_action_types": ["day_vote"]}
    client.calls = 1  # réponse JSON pure, message sans aveu
    with caplog.at_level(logging.WARNING, logger="agents.provider"):
        response = provider.get_action("ia_1", context)
    assert response["action"]["target"] == "human"
    assert [r.getMessage() for r in caplog.records] == [
        "Cible de ia_1 (Ines) donnée par pseudo, ramenée à l'identifiant human",
    ]
