from engine.provider import request_with_retry


class ScriptedProvider:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0
    def get_action(self, player_id, context):
        self.calls += 1
        return self.responses.pop(0)

def test_request_with_retry_returns_first_success():
    provider = ScriptedProvider([{"message": None, "action": None}])
    result = request_with_retry(provider, "ia_1", {}, attempts=2)
    assert result == {"message": None, "action": None}
    assert provider.calls == 1

def test_request_with_retry_retries_once_after_a_none():
    provider = ScriptedProvider([None, {"message": "ok", "action": None}])
    result = request_with_retry(provider, "ia_1", {}, attempts=2)
    assert result == {"message": "ok", "action": None}
    assert provider.calls == 2

def test_request_with_retry_gives_up_after_attempts_exhausted():
    provider = ScriptedProvider([None, None])
    result = request_with_retry(provider, "ia_1", {}, attempts=2)
    assert result is None
    assert provider.calls == 2


# --- FON-03 : relance d'une réponse présente mais invalide -----------------

class RecordingProvider(ScriptedProvider):
    def __init__(self, responses):
        super().__init__(responses)
        self.contexts = []
    def get_action(self, player_id, context):
        self.contexts.append(context)
        return super().get_action(player_id, context)

_BAD = {"message": None, "action": {"type": "day_vote", "target": "Sarah"}}
_GOOD = {"message": None, "action": {"type": "day_vote", "target": "ia_2"}}

def _error_for(response):
    return None if response["action"]["target"] == "ia_2" else "« Sarah » n'est pas un identifiant."

def test_invalid_answer_is_asked_again_with_the_reason():
    provider = RecordingProvider([_BAD, _GOOD])
    result = request_with_retry(provider, "ia_1", {"phase": "jour_vote"}, attempts=2, error_for=_error_for)
    assert result == _GOOD
    assert "previous_error" not in provider.contexts[0]
    assert provider.contexts[1]["previous_error"] == "« Sarah » n'est pas un identifiant."
    assert provider.contexts[1]["phase"] == "jour_vote"

def test_last_invalid_answer_is_returned_when_attempts_are_exhausted():
    provider = RecordingProvider([_BAD, _BAD])
    assert request_with_retry(provider, "ia_1", {}, attempts=2, error_for=_error_for) == _BAD
    assert provider.calls == 2

def test_missing_answer_is_retried_without_a_reason():
    provider = RecordingProvider([None, _GOOD])
    assert request_with_retry(provider, "ia_1", {}, attempts=2, error_for=_error_for) == _GOOD
    assert "previous_error" not in provider.contexts[1]

def test_original_context_is_not_modified():
    context = {"phase": "jour_vote"}
    request_with_retry(RecordingProvider([_BAD, _GOOD]), "ia_1", context, attempts=2, error_for=_error_for)
    assert context == {"phase": "jour_vote"}
