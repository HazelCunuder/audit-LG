import pytest

from agents.schema import ResponseParseError, parse_response


def test_parse_response_accepts_a_null_action():
    result = parse_response('{"message": "salut", "action": null}')
    assert result == {"message": "salut", "action": None}

def test_parse_response_accepts_a_structured_action():
    raw = '{"message": null, "action": {"type": "day_vote", "target": "ia_3"}}'
    result = parse_response(raw)
    assert result == {"message": None, "action": {"type": "day_vote", "target": "ia_3"}}

def test_parse_response_rejects_non_json():
    with pytest.raises(ResponseParseError):
        parse_response("ceci n'est pas du JSON")

def test_parse_response_rejects_missing_keys():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": "salut"}')

def test_parse_response_rejects_unknown_action_type():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": {"type": "fly_away", "target": null}}')

# --- FON-05 : réponse valide entourée de texte ------------------------------

_VOTE = '{"message": "Je vote Sarah.", "action": {"type": "day_vote", "target": "ia_2"}}'
_VOTE_DICT = {"message": "Je vote Sarah.", "action": {"type": "day_vote", "target": "ia_2"}}


@pytest.mark.parametrize("raw", [
    f"Voici ma réponse : {_VOTE}",
    f"```json\n{_VOTE}\n```",
    f"<think>Sarah est suspecte.</think>\n{_VOTE}",
    f"{_VOTE}\nJ'espère que ça vous convient.",
    f"Je réponds {{comme demandé}} : {_VOTE}",  # accolades sans JSON dans la phrase
])
def test_parse_response_extracts_the_answer_from_surrounding_text(raw):
    assert parse_response(raw) == _VOTE_DICT


def test_draft_answer_inside_the_reasoning_is_ignored():
    draft = '{"message": "Je vote Paul.", "action": {"type": "day_vote", "target": "ia_3"}}'
    assert parse_response(f"<think>Brouillon : {draft} Non, plutôt Sarah.</think>{_VOTE}") == _VOTE_DICT


def test_the_same_answer_repeated_is_accepted():
    assert parse_response(f"{_VOTE}\n```json\n{_VOTE}\n```") == _VOTE_DICT


def test_two_different_answers_are_rejected_rather_than_guessed():
    other = '{"message": "Je vote Paul.", "action": {"type": "day_vote", "target": "ia_3"}}'
    with pytest.raises(ResponseParseError):
        parse_response(f"{_VOTE}\n{other}")


@pytest.mark.parametrize("raw", [
    'Voici ma réponse : {"message": "Je pense que',  # JSON tronqué
    'Voici : {"message": null, "action": null, "extra": 1}',  # contrat non respecté
    'Voici : {"message": null, "action": {"type": "fly_away", "target": null}}',
    'Voici l\'action : {"type": "day_vote", "target": "ia_2"}',  # sous-objet seul
])
def test_extracted_text_still_goes_through_strict_validation(raw):
    with pytest.raises(ResponseParseError):
        parse_response(raw)

def test_parse_response_rejects_non_dict_top_level_json():
    with pytest.raises(ResponseParseError):
        parse_response('["salut", null]')
    with pytest.raises(ResponseParseError):
        parse_response('"salut"')

def test_parse_response_rejects_extra_top_level_keys():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": null, "extra": 1}')

def test_parse_response_rejects_non_string_message():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": 42, "action": null}')

def test_parse_response_rejects_action_missing_target_key():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": {"type": "day_vote"}}')

def test_parse_response_rejects_action_with_wrong_target_type():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": {"type": "day_vote", "target": 3}}')

def test_parse_response_rejects_non_dict_action():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": "day_vote"}')

def test_parse_response_rejects_pass_action_type_absent_from_enum():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": {"type": "pass", "target": null}}')

def test_parse_response_rejects_unhashable_action_type():
    with pytest.raises(ResponseParseError):
        parse_response('{"message": null, "action": {"type": ["day_vote"], "target": null}}')

def test_parse_response_drops_a_message_dominated_by_chinese_characters():
    raw = '{"message": "安静注视却以为那只是静观之密。好了 每天一起团结", "action": null}'
    assert parse_response(raw) == {"message": None, "action": None}

def test_parse_response_drops_a_message_mixing_french_and_chinese():
    raw = (
        '{"message": "Entendez-vous, ne faites pas semblant que Jean avait '
        'disparu par hasard ? 限定于新计划小人物当一座大城市的杀手在市民倒下后召开了会议讨论如何联合同一个敌人", '
        '"action": null}'
    )
    assert parse_response(raw) == {"message": None, "action": None}

def test_parse_response_keeps_the_action_when_only_the_message_is_chinese():
    raw = '{"message": "安静注视却以为那只是静观之密。好了 每天一起团结", "action": {"type": "day_vote", "target": "ia_2"}}'
    assert parse_response(raw) == {"message": None, "action": {"type": "day_vote", "target": "ia_2"}}

def test_parse_response_still_rejects_an_invalid_action_next_to_a_chinese_message():
    raw = '{"message": "安静注视却以为那只是静观之密。好了 每天一起团结", "action": {"type": "inconnu", "target": null}}'
    with pytest.raises(ResponseParseError):
        parse_response(raw)

def test_parse_response_accepts_a_normal_french_message():
    result = parse_response('{"message": "Je pense que c\'est Ethan le loup.", "action": null}')
    assert result["message"] == "Je pense que c'est Ethan le loup."

def test_parse_response_accepts_a_french_message_with_guillemets_and_a_name():
    raw = '{"message": "« Bon, on vote ? » a dit Zhāng, un peu vite à mon goût.", "action": null}'
    result = parse_response(raw)
    assert "Zhāng" in result["message"]

def test_parse_response_accepts_null_message_unaffected_by_the_language_check():
    result = parse_response('{"message": null, "action": {"type": "day_vote", "target": "ia_3"}}')
    assert result["message"] is None


# --- COUT-02 : messages d'IA bornés à 500 caractères ---------------------------

import json as _json  # noqa: E402

from agents.schema import truncate_message  # noqa: E402
from engine.models import MAX_MESSAGE_LEN  # noqa: E402


def _raw(message):
    return _json.dumps({"message": message, "action": None})


def test_long_ai_message_is_truncated_to_the_shared_limit():
    message = parse_response(_raw("bla " * 2500))["message"]
    assert len(message) <= MAX_MESSAGE_LEN == 500
    assert message.endswith("…")


def test_truncation_cuts_on_a_word_boundary():
    text = ("Je soupçonne fortement Benji depuis le début " * 20).strip()
    cut = truncate_message(text)
    assert len(cut) <= 500
    assert cut.endswith("…")
    assert text.startswith(cut[:-1])
    assert not cut[:-1].endswith(" ")
    assert text[len(cut) - 1] == " "  # la coupe tombe entre deux mots


def test_message_at_the_limit_is_left_untouched():
    text = "a" * 500
    assert parse_response(_raw(text))["message"] == text


def test_a_single_giant_word_is_still_capped():
    cut = truncate_message("x" * 2000)
    assert len(cut) == 500 and cut.endswith("…")


def test_action_is_kept_when_the_message_is_truncated():
    raw = _json.dumps({"message": "z " * 1000, "action": {"type": "day_vote", "target": "ia_1"}})
    data = parse_response(raw)
    assert data["action"] == {"type": "day_vote", "target": "ia_1"}
    assert len(data["message"]) <= 500


def test_truncation_keeps_the_last_complete_sentence_without_ellipsis():
    text = "Je soupçonne Benji depuis hier soir. " * 20
    cut = truncate_message(text)
    assert len(cut) <= 500
    assert cut.endswith("hier soir.")
    assert "…" not in cut


def test_truncation_keeps_french_closing_quotes():
    cut = truncate_message("« Tu mens ! » " * 60)
    assert cut.endswith("« Tu mens ! »")


def test_a_number_with_a_dot_is_not_a_sentence_end():
    cut = truncate_message("Le score est de 3.14 points " * 30)
    assert cut.endswith("…")  # aucune vraie fin de phrase : coupe sur un mot


def test_too_early_sentence_end_falls_back_to_a_word_cut():
    # Garder seulement « Oui. » ferait perdre presque tout le message.
    cut = truncate_message("Oui. " + "je ne sais pas trop quoi penser " * 30)
    assert cut.endswith("…")
    assert len(cut) > 250


def test_extraction_is_logged_as_a_warning_to_measure_its_frequency(caplog):
    # Sans configuration LOGGING, seuls les avertissements apparaissent dans les journaux.
    with caplog.at_level("WARNING", logger="agents.schema"):
        parse_response(f"Voici ma réponse : {_VOTE}")
    assert "extraite d'un texte non conforme" in caplog.text
