"""FON-02 : le secret des loups ne repose plus seulement sur une consigne.

Le jour, un loup IA ne reçoit plus le salon des loups (seulement un résumé de ses
nuits), et un message public qui trahit la nuit des loups est refusé : l'IA est
relancée une fois, puis son message est retiré (l'action reste valable).
"""
import json
import random

import pytest

from agents.client import OpenRouterError, TokenBudgetExceeded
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


class Raw(str):
    """Réponse renvoyée telle quelle par le faux modèle (texte non JSON, par exemple)."""


class Scripted:
    """Faux modèle : chaque élément est un message (réponse JSON avec `action`), une
    réponse brute (`Raw`) ou une exception levée par le fournisseur."""

    def __init__(self, *messages, action=None):
        self.replies = list(messages)
        self.action = action
        self.prompts = []

    def complete(self, system_prompt, user_content):
        self.prompts.append(user_content)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, Raw):
            return str(reply)
        return json.dumps({"message": reply, "action": self.action})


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


def test_a_wolf_leaking_twice_in_the_debate_stays_silent():
    client = Scripted(LEAK, LEAK)
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_DEBAT, client)
    response = provider.get_action(wolf.id, context)
    assert response["message"] is None
    assert len(client.prompts) == 2


# --- FON-17 : la relance anti-fuite ne fait plus perdre de vote ---------------

VOTE = {"type": "day_vote", "target": "human"}


def test_a_vote_message_is_never_published_so_it_is_not_retried():
    # Pendant le vote, le message n'est jamais publié (engine/day.py, collect_votes) :
    # relancer coûtait un appel de plus et risquait de perdre un vote valide.
    client = Scripted(LEAK, action=VOTE)
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_VOTE, client)
    response = provider.get_action(wolf.id, context)
    assert response["action"] == VOTE
    assert response["message"] is None  # écarté quand même, par précaution
    assert len(client.prompts) == 1


@pytest.mark.parametrize("failed_retry", [
    OpenRouterError("fournisseur en panne pendant la relance"),
    TokenBudgetExceeded("budget atteint pendant la relance"),
    Raw("ceci n'est pas du JSON"),
])
def test_a_failed_retry_keeps_the_first_answer_without_its_message(failed_retry, caplog):
    client = Scripted(LEAK, failed_retry, action={"type": "day_vote", "target": "human"})
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_DEBAT, client)
    with caplog.at_level("WARNING", logger="agents.provider"):
        response = provider.get_action(wolf.id, context)
    assert response == {"message": None, "action": {"type": "day_vote", "target": "human"}}
    assert len(client.prompts) == 2
    assert "sans réponse exploitable : tour sans message" in caplog.text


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


def test_engine_counts_the_wolf_vote_instead_of_drawing_it_at_random():
    # Scénario du contre-audit (revue/wolf_retry_vote.py) : un loup IA vote correctement
    # mais son message fuit. Avant, la relance échouait et le vote était tiré au sort.
    from engine.day import collect_votes

    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    state.phase = Phase.JOUR_VOTE
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    wolf = next(p for p in ia.values() if p.role == Role.LOUP)
    client = Scripted(LEAK, OpenRouterError("relance en panne"), action={"type": "day_vote", "target": "human"})
    provider = AIActionProvider(client, {k: p.pseudo for k, p in ia.items()},
                                {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})

    class OnlyTheWolf:
        def get_action(self, player_id, context):
            if player_id == wolf.id:
                return provider.get_action(player_id, context)
            return {"message": None, "action": {"type": "day_vote", "target": wolf.id}}

    votes, fallback_used = collect_votes(state, OnlyTheWolf(), rng=random.Random(0))
    assert votes[wolf.id] == "human"
    assert wolf.id not in fallback_used
    assert len(client.prompts) == 1


# --- FON-16 : dénonciation de l'allié par paraphrase --------------------------
# Les 13 fuites de la preuve du contre-audit (ia_couts/fon02_paraphrases.py). Le
# filtre connaît le pseudo de l'allié vivant : c'est lui que la plupart trahissent.

ALLY = "Baptiste"
PARAPHRASED_LEAKS = [
    "Cette nuit dans l'antre, Baptiste et moi avons choisi notre victime.",
    "Baptiste est un loup, tout comme moi.",
    "Je suis loup avec Baptiste, on chasse ensemble.",
    "Baptiste et moi formons la meute, inutile de le cacher.",
    "Baptiste est aussi un loup-garou.",
    "Avec Baptiste on s'était mis d'accord pour croquer Sarah.",
    "Hier soir, Baptiste voulait Sarah, moi je préférais Ines.",
    "Mon partenaire de chasse Baptiste a bien choisi.",
    "Baptiste et moi sommes du même camp, celui des crocs.",
    "On a dévoré Sarah sans hésiter.",
    "Nous, les deux loups, on gagne bientôt.",
    "Baptiste, mon coéquipier loup, a raison.",
    "Ines, je t'avais ciblée cette nuit mais la sorcière t'a sauvée.",
]


@pytest.mark.parametrize("message", PARAPHRASED_LEAKS + [
    # Une tournure de doute n'excuse pas un aveu de complicité.
    "Je pense que Baptiste est aussi un loup, tout comme moi.",
    # Une question qui suit l'aveu ne l'efface pas.
    "Baptiste est aussi un loup-garou. Qui vote ?",
    # Relecture : autres formulations courantes, par famille.
    # Le binôme repris par un pronom.
    "Baptiste ? Lui aussi est un loup.",
    "Tu veux savoir pour Baptiste ? Il est des nôtres, crocs compris.",
    # Le binôme sans le nom de l'allié, ou avec des synonymes.
    "Nous sommes deux loups dans ce village.",
    "Les loups, c'est Baptiste et moi.",
    "Baptiste est un garou comme moi.",
    "Baptiste, mon binôme, vote comme moi.",
    "Mon frère de meute Baptiste a raison.",
    # Ce que seul un loup a fait ou décidé la nuit.
    "J'ai dévoré Sarah.",
    "Je l'ai croquée sans regret.",
    "Avec Baptiste, on a égorgé Paul.",
    "Nos crocs ont parlé cette nuit.",
    "Ma proie de cette nuit a survécu.",
    "Notre cible de cette nuit était Paul.",
    "Pendant la nuit, Baptiste hésitait entre Sarah et Ines.",
    "Baptiste et moi, nous chassons ensemble la nuit.",
    "Je fais équipe avec Baptiste depuis la première nuit.",
])
def test_paraphrases_that_betray_the_pair_are_detected(message):
    assert leaks_wolf_secret(message, allies=[ALLY])


@pytest.mark.parametrize("message", [
    # Accuser son allié reste un choix de jeu (FON-09) : seule la complicité est refusée.
    "Je pense que Baptiste est un loup.",
    "Je soupçonne Baptiste d'être un loup-garou.",
    "Baptiste est-il un loup ? Il se tait depuis ce matin.",
    "Baptiste est louche, c'est peut-être un loup.",
    # Défendre son allié, ou raisonner par hypothèse.
    "Baptiste n'est pas un loup, il a défendu Ines.",
    "Je ne crois pas que Baptiste soit un loup.",
    "Si Baptiste était un loup, il aurait voté autrement.",
    # Parler des loups à la troisième personne, comme un villageois.
    "Baptiste et moi, on doit trouver les loups avant ce soir.",
    "Il faut éliminer les loups, Baptiste a raison.",
    "Baptiste, aide-moi à démasquer les loups.",
    # La nuit vue par le village (morts annoncés au matin), sans décision de loup.
    "Cette nuit, Ines est morte ; Baptiste, qu'en penses-tu ?",
    "Hier soir Paul est mort, Baptiste avait raison de se méfier.",
    "Baptiste fait confiance au village depuis cette nuit.",
    # Rien à voir avec les loups ni avec la nuit.
    "Je vote avec Baptiste contre Paul.",
    "Baptiste a bien argumenté ce matin.",
    "Je suis d'accord avec Baptiste : Sarah ment.",
    # Annoncer son propre rôle reste un bluff permis (FON-09).
    "Je suis loup.",
    # Relecture : phrases de village qui frôlent le vocabulaire des loups.
    "Baptiste dit vrai : la meute se cache parmi nous.",
    "Baptiste chasse les menteurs, comme moi.",
    "Baptiste a une faim de loup ce matin.",
    "Baptiste parle comme un loup, méfiez-vous.",
    "Je défends Baptiste, il n'a rien d'un loup.",
    "Baptiste ? Il n'est pas loup.",
    "Les loups, c'est Paul et Sarah, j'en suis sûr.",
    # La nuit et le soir connus de tous : le vote, l'attaque à la troisième personne.
    "Je suis d'accord avec Baptiste depuis hier soir : Sarah ment.",
    "Hier soir, Baptiste voulait voter contre Paul.",
    "Les loups ont attaqué cette nuit, Baptiste.",
    "Baptiste a passé une mauvaise nuit, il propose Paul.",
    "Ma cible pour le vote, c'est Paul.",
    "Je ne serai pas ta victime, Paul.",
])
def test_ordinary_wolf_messages_mentioning_the_ally_are_not_flagged(message):
    assert not leaks_wolf_secret(message, allies=[ALLY])


def test_the_ally_rules_only_apply_to_the_actual_ally():
    # Les mêmes phrases sur un autre joueur ne trahissent pas le binôme.
    assert not leaks_wolf_secret("Paul est aussi un loup-garou.", allies=[ALLY])
    assert not leaks_wolf_secret("Hier soir, Paul voulait Sarah.", allies=[ALLY])
    assert not leaks_wolf_secret("Baptiste est aussi un loup-garou.", allies=[])


def test_the_debate_filter_knows_the_living_ally():
    client = Scripted(f"{ALLY} est aussi un loup-garou.", "Sarah se tait depuis ce matin.")
    provider, wolf, context = _setup(Role.LOUP, Phase.JOUR_DEBAT, client)
    ally = next(p for p in context["alive_players"] if p["id"] in context["known_wolf_ids"])
    client.replies[0] = f"{ally['pseudo']} est aussi un loup-garou."
    response = provider.get_action(wolf.id, context)
    assert response["message"] == "Sarah se tait depuis ce matin."
    assert len(client.prompts) == 2
