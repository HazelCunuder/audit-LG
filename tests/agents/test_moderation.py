"""SEC-07 et SEC-14 : filtre de modération basique."""

import pytest

from agents.moderation import is_blocked


@pytest.mark.parametrize("text", [
    "sale arabe",
    "Sale  JUIF va",
    "espèce de pédé",
    "les nègres dehors",
    "Sieg Heil",
    "mort aux juifs",
])
def test_hateful_messages_are_blocked(text):
    assert is_blocked(text)


@pytest.mark.parametrize("text", [
    # Séparateurs (SEC-14).
    "sale_arabe", "sale.arabe", "sale-arabe", "Heil-Hitler",
    # Caractères invisibles : espace sans chasse, trait d'union conditionnel, liant.
    "sale​arabe", "sale­arabe", "sa‍le arabe", "sale arabe",
    # Chiffres et symboles à la place des lettres.
    "s4le arabe", "sale arab3", "n3gro", "p3dé", "$ale juif",
    # Lettres espacées.
    "s a l e  a r a b e", "n.e.g.r.o",
])
def test_obfuscated_hateful_messages_are_blocked(text):
    assert is_blocked(text), text


@pytest.mark.parametrize("text", [
    "salope", "grosse pute", "connard", "Espèce de connasse !", "sale femme",
])
def test_sexist_insults_are_blocked(text):
    assert is_blocked(text), text


@pytest.mark.parametrize("text", [
    "va te pendre", "suicide-toi", "Pends-toi.", "va te suicider", "fous-toi en l'air",
])
def test_incitement_to_suicide_is_blocked(text):
    assert is_blocked(text), text


@pytest.mark.parametrize("text", [
    "Je pense que Sarah est loup, on la tue ce soir ?",
    "Votons pour éliminer Benji, il ment depuis le début.",
    "Une randonnée pédestre, ça te dit ?",
    "Ce village est mort de peur.",
    "On le tue, toi tu votes pour qui ?",
    "Il y a 2 loups, a priori 1 seul est encore en vie.",
    "Quelle dispute ! Le député est réputé honnête.",
    "Putain, Sarah ment depuis le début !",
    "Je vote contre ia_1, il a menti au tour 3.",
    "Il faut le tuer avant qu'il ne nous tue tous.",
    "",
    None,
])
def test_game_vocabulary_and_ordinary_words_pass(text):
    assert not is_blocked(text), text
