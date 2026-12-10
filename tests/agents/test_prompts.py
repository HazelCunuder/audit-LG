import pytest

from agents.prompts import (
    PERSONALITY_FRAGMENTS,
    PROMPT_GENERAL_TEMPLATE,
    ROLE_FRAGMENTS,
    assemble_system_prompt,
)
from engine.models import Role


def test_assemble_system_prompt_concatenates_general_role_and_personality_in_order():
    prompt = assemble_system_prompt("Fatima", Role.SORCIERE, "stratege")
    general_pos = prompt.index("Tu es Fatima")
    role_pos = prompt.index(ROLE_FRAGMENTS[Role.SORCIERE])
    personality_pos = prompt.index(PERSONALITY_FRAGMENTS["stratege"])
    assert general_pos < role_pos < personality_pos

def test_general_block_substitutes_the_drawn_name():
    prompt = assemble_system_prompt("Sofia", Role.VILLAGEOIS, "paranoiaque")
    assert "Tu es Sofia" in prompt
    assert "{nom}" not in prompt

def test_role_fragments_cover_exactly_the_three_roles():
    assert set(ROLE_FRAGMENTS) == {Role.LOUP, Role.SORCIERE, Role.VILLAGEOIS}

def test_personality_fragments_cover_exactly_the_five_slugs():
    assert set(PERSONALITY_FRAGMENTS) == {"mauvais_joueur", "stratege", "impatient", "paranoiaque", "manipulateur"}

def test_general_block_states_the_json_response_contract():
    assert '"message"' in PROMPT_GENERAL_TEMPLATE
    assert '"action"' in PROMPT_GENERAL_TEMPLATE

def test_general_block_forbids_denying_being_an_ai():
    assert "intelligence artificielle" in PROMPT_GENERAL_TEMPLATE


def test_the_human_is_not_presented_as_an_opponent():
    # Un loup IA peut avoir l'humain pour allié : le prompt ne doit pas l'opposer d'office.
    assert "contre un joueur humain" not in PROMPT_GENERAL_TEMPLATE
    assert "allié" in PROMPT_GENERAL_TEMPLATE


def test_impulsive_personalities_never_reveal_their_role():
    for slug in ("mauvais_joueur", "impatient", "paranoiaque"):
        fragment = PERSONALITY_FRAGMENTS[slug]
        assert "tu peux révéler ton rôle" not in fragment, slug
        assert "tu ne révèles jamais ton rôle" in fragment, slug


def test_strategic_personalities_bluff_about_roles():
    # FON-09 : elles ne « révèlent » pas leur rôle, elles bluffent (vrai ou faux).
    assert "Le bluff sur ton rôle, vrai ou faux" in PERSONALITY_FRAGMENTS["stratege"]
    assert "Annoncer un rôle, vrai ou faux" in PERSONALITY_FRAGMENTS["manipulateur"]


def test_personality_never_replaces_actual_play():
    assert "ne remplace pas le jeu" in PROMPT_GENERAL_TEMPLATE
    assert "N'invente aucun fait" in PROMPT_GENERAL_TEMPLATE


def test_general_block_does_not_assume_a_public_debate():
    # Les règles du débat (argumenter, réagir à la nuit) vivent dans la scène
    # du jour : dans le bloc général, elles s'appliquaient aussi à l'antre des
    # loups et poussaient à inventer des soupçons la première nuit.
    assert "faire avancer la partie" not in PROMPT_GENERAL_TEMPLATE
    assert "évènements de la nuit" not in PROMPT_GENERAL_TEMPLATE
    assert "la scène t'est décrite" in PROMPT_GENERAL_TEMPLATE


def test_wolves_talk_privately_and_frankly_at_night():
    loup = ROLE_FRAGMENTS[Role.LOUP]
    assert "salon privé que personne d'autre ne lit" in loup
    assert "Inutile de convaincre ou de manipuler" in loup
    assert "personne n'est suspect" in loup
    assert "au hasard, c'est normal" in loup


def test_agents_know_they_cannot_see_the_other_players():
    # Sans ça, un loup imaginait une vraie table : « tout le monde la regarde »,
    # « elle a l'air timide », alors que personne n'avait encore rien écrit.
    assert "Tu ne vois pas les autres joueurs" in PROMPT_GENERAL_TEMPLATE


def test_personality_reflexes_are_tied_to_the_debate():
    # La première nuit, personne n'a hésité ni parlé : ces réflexes ne valent que pour le débat.
    assert "pendant le débat, tu accuses sur une simple impression" in PERSONALITY_FRAGMENTS["mauvais_joueur"]
    assert "Pendant le débat, tu soupçonnes" in PERSONALITY_FRAGMENTS["impatient"]
    assert "Dans le débat, tu interprètes chaque silence" in PERSONALITY_FRAGMENTS["paranoiaque"]


def test_out_of_universe_wording_is_forbidden():
    assert "univers du village" in PROMPT_GENERAL_TEMPLATE


def test_grammatical_gender_follows_the_character():
    assert "une joueuse" in assemble_system_prompt("Ines", Role.VILLAGEOIS, "stratege")
    assert "une joueuse" in assemble_system_prompt("Sarah", Role.LOUP, "impatient")
    assert "un joueur" in assemble_system_prompt("Benji", Role.VILLAGEOIS, "stratege")


def test_impulsive_reflexes_are_triggered_by_the_situation():
    assert "dès que le débat traîne" in PERSONALITY_FRAGMENTS["impatient"]
    assert "tu veux voter tout de suite" not in PERSONALITY_FRAGMENTS["impatient"]
    assert "Seulement quand on te soupçonne" in PERSONALITY_FRAGMENTS["mauvais_joueur"]


def test_wolf_role_does_not_assume_the_ally_is_alive():
    """QUAL-13 : « tu retrouves ton allié » était affirmé même allié mort."""
    from agents.prompts import ROLE_FRAGMENTS
    from engine.models import Role

    wolf = ROLE_FRAGMENTS[Role.LOUP]
    assert "tant que ton allié loup est en vie" in wolf
    assert "Si ton allié est mort, tu choisis seul la victime." in wolf


def test_general_rules_forbid_speaking_for_another_player():
    """QUAL-19 : une IA a écrit dans son message une réplique d'un autre joueur."""
    from agents.prompts import assemble_system_prompt
    from engine.models import Role

    prompt = assemble_system_prompt("Ines", Role.VILLAGEOIS, "stratege")
    assert "Parle uniquement en ton nom" in prompt
    assert "n'écris jamais de réplique à la place d'un autre joueur" in prompt


def test_general_prompt_states_the_message_length_limit():
    # COUT-02 : la consigne évite que la troncature à 500 caractères coupe une phrase.
    from agents.prompts import PROMPT_GENERAL_TEMPLATE
    assert "500 caractères au plus" in PROMPT_GENERAL_TEMPLATE


# --- FON-09 : une seule règle sur le rôle, sans contradiction ----------------

_IMPULSIVE = ("mauvais_joueur", "impatient", "paranoiaque")
_CALCULATING = ("stratege", "manipulateur")
_RULE = ("Ne révèle jamais ton rôle réel par aveu, maladresse ou pression. "
         "Annoncer un rôle, le tien ou un autre, est un bluff invérifiable : "
         "permis, même vrai, si c'est un coup calculé pour ton camp.")


def test_general_block_separates_confession_from_bluff():
    assert _RULE in PROMPT_GENERAL_TEMPLATE


def test_roles_carry_no_reveal_rule_of_their_own():
    # La règle est dans le bloc général : un rôle qui donne sa propre permission ou sa
    # propre interdiction contredirait certaines personnalités (FON-09).
    for role, fragment in ROLE_FRAGMENTS.items():
        assert "révél" not in fragment and "révèle" not in fragment, role
        assert "sauf si" not in fragment, role


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("slug", _IMPULSIVE + _CALCULATING)
def test_every_combination_gets_the_same_rule_without_contradiction(role, slug):
    prompt = assemble_system_prompt("Ines", role, slug)
    assert prompt.count(_RULE) == 1
    # Plus aucune permission de « révéler » : seulement le bluff, permis à tous.
    assert "peux révéler" not in prompt
    assert "ne révèle jamais que tu es loup" not in prompt
    if slug in _IMPULSIVE:
        # Pas d'aveu sous le coup de l'émotion : cohérent avec la règle générale.
        assert "tu ne révèles jamais ton rôle réel" in prompt


# FON-12 : les fragments de personnalité sont envoyés aux joueuses comme aux
# joueurs ; ils ne doivent rien accorder au masculin. Adjectifs relevés au
# contre-audit, et leurs formes féminines pour l'autre sens.
MASCULINE_ONLY = (
    "mauvais joueur", "mauvais perdant", "stratège froid", "méthodique", "posé", "extrêmement impatient",
    "pressé", "agacé", "Anxieux", "paniqué", "charmant", "chaleureux", "persuasif", "Accusé,",
    "mauvais, pas stupide",
)
FEMININE_ONLY = ("mauvaise joueuse", "froide", "posée", "impatiente", "pressée", "paniquée",
                 "charmante", "chaleureuse", "persuasive", "Accusée,")


def test_personality_fragments_are_gender_neutral():
    import re

    for slug, fragment in PERSONALITY_FRAGMENTS.items():
        for word in MASCULINE_ONLY + FEMININE_ONLY:
            assert not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", fragment), (slug, word)


def test_a_female_player_prompt_has_no_masculine_self_description():
    from agents.prompts import assemble_system_prompt
    from engine.models import Role
    from engine.roster import FEMININE_NAMES

    for name in FEMININE_NAMES:
        for slug in PERSONALITY_FRAGMENTS:
            prompt = assemble_system_prompt(name, Role.VILLAGEOIS, slug)
            assert "Tu es une joueuse" in prompt
            personality = prompt[prompt.index("Personnalité :"):]
            for word in MASCULINE_ONLY:
                assert word not in personality, (name, slug, word)
