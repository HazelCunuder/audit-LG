"""SEC-07 : filtre de modération basique."""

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
    "Je pense que Sarah est loup, on la tue ce soir ?",
    "Votons pour éliminer Benji, il ment depuis le début.",
    "Une randonnée pédestre, ça te dit ?",
    "Ce village est mort de peur.",
    "",
    None,
])
def test_game_vocabulary_and_ordinary_words_pass(text):
    assert not is_blocked(text)
