"""FON-02 : le secret des loups ne repose plus seulement sur une consigne.

Le jour, un loup IA ne reçoit plus le salon des loups (seulement un résumé de ses
nuits), et un message public qui trahit la nuit des loups est refusé : l'IA est
relancée une fois, puis son message est retiré (l'action reste valable).
"""
import json
import random

import pytest

from agents.provider import WOLF_LEAK_RETRY_INSTRUCTION, AIActionProvider, leaks_wolf_secret
from engine.context import build_context
from engine.models import Phase, Role
from engine.roster import new_game


@pytest.mark.parametrize("message", [
    "Cette nuit dans l'antre, Benji et moi avons choisi notre victime.",
    "On a dévoré Sarah, elle ne parlera plus.",
    "Cette nuit, on a choisi Baptiste parce qu'il nous soupçonnait.",
    "Benji et moi avons choisi Sarah cette nuit.",
    "Benji, mon allié, ne dira rien.",
    "Le SALON DES LOUPS était calme.",
    "Nos victimes ne parlent plus.",
    "Benji et moi sommes loups, mais ça ne change rien.",
    "Nous sommes les loups, et alors ?",
    "Benji est loup comme moi.",
    "Benji et moi, on est loups.",
])
def test_messages_that_betray_the_wolves_are_detected(message):
    assert leaks_wolf_secret(message)


@pytest.mark.parametrize("message", [
    "Hier, on a éliminé Sarah au vote.",
    "On a choisi de voter contre Benji, et alors ?",
    "Benji et moi avons choisi de voter contre Ines.",
    "La victime de cette nuit est Ines.",
    "Je rentre dans le vif du sujet : qui ment ?",
    "Nos cibles pour le vote : Benji ou Sarah.",
    "Je suis loup.",  # annoncer son propre rôle, même vrai, est un bluff permis (FON-09)
    "Oui, c'est moi le loup-garou, votez donc pour moi !",
    "Je ne suis pas un loup, je vous le jure.",
    "Si je suis loup, pourquoi aurais-je défendu Sarah ?",  # raisonnement par l'absurde
    "Je suis sûr que Paul est un loup.",
    "Je suis louche, d'accord, mais pas coupable.",
    "Je pense que Benji est un loup.",  # accuser, même son allié : choix de jeu
    "Nous sommes tous du même village, calmons-nous.",
    "On est loin d'avoir trouvé les loups.",
    "Il faut qu'on vote contre les loups comme moi je le pense.",
    None,
    "",
])
def test_ordinary_debate_messages_are_not_flagged(message):
    assert not leaks_wolf_secret(message)


class Scripted:
    def __init__(self, *messages, action=None):
        self.replies = [json.dumps({"message": m, "action": action}) for m in messages]
        self.prompts = []

    def complete(self, system_prompt, user_content):
        self.prompts.append(user_content)
        return self.replies.pop(0)


def _setup(role, phase, client):
    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    provider = AIActionProvider(client, {k: p.pseudo for k, p in ia.items()},
                                {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
    player = next(p for p in ia.values() if p.role == role)
    state.phase, state.cycle = phase, 2
    return provider, player, build_context(state, player, [])


LEAK = "Cette nuit dans l'antre, on a choisi notre victime."


def test_a_leaking_wolf_is_asked_once_to_rephrase():
    client = Scripted(LEAK, "Je trouve Ines bien silencieuse.")
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_DEBAT, client)
    response = provider.get_action(wolf.id, context)
    assert response["message"] == "Je trouve Ines bien silencieuse."
    assert len(client.prompts) == 2
    assert client.prompts[1].endswith(WOLF_LEAK_RETRY_INSTRUCTION)


def test_a_wolf_leaking_twice_loses_its_message_but_keeps_its_vote():
    client = Scripted(LEAK, LEAK, action={"type": "day_vote", "target": "human"})
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_VOTE, client)
    response = provider.get_action(wolf.id, context)
    assert response["message"] is None
    assert response["action"] == {"type": "day_vote", "target": "human"}
    assert len(client.prompts) == 2


def test_wolves_may_talk_freely_in_their_den_at_night():
    client = Scripted(LEAK)
    provider, wolf, context = _setup(Role.LOUP, Phase.NUIT_LOUPS, client)
    assert provider.get_action(wolf.id, context)["message"] == LEAK
    assert len(client.prompts) == 1


def test_villagers_are_not_filtered():
    client = Scripted("Mon allié Benji a raison : on doit voter.")
    provider, villager, context = _setup(Role.VILLAGEOIS, Phase.JOUR_DEBAT, client)
    assert provider.get_action(villager.id, context)["message"].startswith("Mon allié")
    assert len(client.prompts) == 1


def test_wolf_day_prompt_contains_the_night_summary_but_not_the_den():
    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    wolves = [w for w in state.wolves()]
    victim = next(p for p in state.players.values() if p.role != Role.LOUP and not p.is_human)
    state.wolf_room_log.append({"author": wolves[1].id, "text": "Secret de l'antre : on vise " + victim.pseudo})
    for w in wolves:
        state.record_night_action(w.id, "night_kill_target", victim.id)
    victim.alive = False
    state.phase, state.cycle = Phase.JOUR_DEBAT, 2
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    provider = AIActionProvider(Scripted(), {k: p.pseudo for k, p in ia.items()},
                                {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
    prompt = provider._build_user_content(wolves[0].id, build_context(state, wolves[0], []))
    assert "Secret de l'antre" not in prompt
    assert "[Salon loups]" not in prompt
    assert f"les loups ont désigné {victim.pseudo} comme victime (mort)" in prompt
    assert "seuls les loups les connaissent" in prompt
