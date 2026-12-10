import pytest
import requests

from agents.client import FallbackClient, GroqClient, GroqError, OpenRouterClient, OpenRouterError


class FakeResponse:
    def __init__(self, status_code, payload, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
    def json(self):
        return self._payload

class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
    def post(self, url, json, headers, timeout):
        self.requests.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

def ok_response(text):
    return FakeResponse(200, {"choices": [{"message": {"content": text}}]})

def test_complete_returns_assistant_text_on_success():
    session = FakeSession([ok_response("salut")])
    client = OpenRouterClient(models=["m/free"], api_key="k", session=session)
    assert client.complete("sys", "user") == "salut"
    assert session.requests[0]["json"]["model"] == "m/free"
    assert session.requests[0]["timeout"] == 8.0  # PERF-01 : délai HTTP de 8 s

def test_complete_tries_the_next_model_after_the_first_fails():
    session = FakeSession([FakeResponse(500, {}), ok_response("secours")])
    client = OpenRouterClient(models=["m/free", "m2/free"], api_key="k", session=session)
    assert client.complete("sys", "user") == "secours"
    assert session.requests[1]["json"]["model"] == "m2/free"

def test_complete_tries_every_model_in_order_until_one_succeeds():
    session = FakeSession([FakeResponse(500, {}), FakeResponse(500, {}), ok_response("troisieme")])
    client = OpenRouterClient(models=["m/free", "m2/free", "m3/free"], api_key="k", session=session)
    assert client.complete("sys", "user") == "troisieme"
    assert session.requests[0]["json"]["model"] == "m/free"
    assert session.requests[1]["json"]["model"] == "m2/free"
    assert session.requests[2]["json"]["model"] == "m3/free"

def test_complete_raises_when_every_model_fails():
    session = FakeSession([FakeResponse(500, {}), FakeResponse(500, {})])
    client = OpenRouterClient(models=["m/free", "m2/free"], api_key="k", session=session)
    with pytest.raises(OpenRouterError):
        client.complete("sys", "user")

def test_complete_raises_with_a_single_model_configured():
    session = FakeSession([FakeResponse(500, {})])
    client = OpenRouterClient(models=["m/free"], api_key="k", session=session)
    with pytest.raises(OpenRouterError):
        client.complete("sys", "user")

def test_complete_raises_immediately_with_no_models_configured():
    session = FakeSession([])
    client = OpenRouterClient(models=[], api_key="k", session=session)
    with pytest.raises(OpenRouterError):
        client.complete("sys", "user")
    assert session.requests == []

def test_constructor_reads_models_from_environment(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODELS", "env/free,env2/free")
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")
    client = OpenRouterClient(session=FakeSession([]))
    assert client.models == ["env/free", "env2/free"]

def test_models_env_var_is_split_on_commas_and_whitespace_trimmed(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODELS", " m/free , m2/free ,, ")
    client = OpenRouterClient(api_key="k", session=FakeSession([]))
    assert client.models == ["m/free", "m2/free"]

def test_no_models_env_var_uses_the_default_models(monkeypatch):
    # QUAL-20 : avant, la liste était vide et une clé OpenRouter seule ne servait à rien.
    monkeypatch.delenv("OPENROUTER_MODELS", raising=False)
    client = OpenRouterClient(api_key="k", session=FakeSession([]))
    assert client.models == list(OpenRouterClient.DEFAULT_MODELS)

def test_complete_raises_openroutererror_on_malformed_200_response():
    session = FakeSession([FakeResponse(200, {"choices": []})])
    client = OpenRouterClient(models=["m/free"], api_key="k", session=session)
    with pytest.raises(OpenRouterError):
        client.complete("sys", "user")

def test_complete_tries_the_next_model_after_a_malformed_200_response():
    session = FakeSession([FakeResponse(200, {"id": "x"}), ok_response("secours")])
    client = OpenRouterClient(models=["m/free", "m2/free"], api_key="k", session=session)
    assert client.complete("sys", "user") == "secours"
    assert session.requests[1]["json"]["model"] == "m2/free"

def test_complete_treats_a_network_timeout_as_a_failed_attempt_and_tries_the_next_model():
    session = FakeSession([requests.exceptions.Timeout("timed out"), ok_response("secours")])
    client = OpenRouterClient(models=["m/free", "m2/free"], api_key="k", session=session)
    assert client.complete("sys", "user") == "secours"
    assert session.requests[1]["json"]["model"] == "m2/free"

def test_complete_raises_openroutererror_on_network_timeout_with_a_single_model():
    session = FakeSession([requests.exceptions.Timeout("timed out")])
    client = OpenRouterClient(models=["m/free"], api_key="k", session=session)
    with pytest.raises(OpenRouterError):
        client.complete("sys", "user")


# ---- GroqClient : la logique HTTP/retry est déjà couverte ci-dessus via la
# base partagée _ChatCompletionClient, on vérifie juste ce qui lui est propre.

def test_groq_client_posts_to_the_groq_endpoint_with_bearer_auth():
    session = FakeSession([ok_response("salut")])
    client = GroqClient(models=["m/groq"], api_key="k", session=session)
    client.complete("sys", "user")
    assert session.requests[0]["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert session.requests[0]["headers"]["Authorization"] == "Bearer k"

def test_groq_client_defaults_to_models_still_served_by_groq(monkeypatch):
    # llama-3.1-8b-instant a été retiré par Groq (404 constaté le 2026-11-06).
    monkeypatch.delenv("GROQ_MODELS", raising=False)
    client = GroqClient(api_key="k", session=FakeSession([]))
    assert client.models == ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]

def test_groq_client_reads_models_from_environment(monkeypatch):
    monkeypatch.setenv("GROQ_MODELS", "env/groq,env2/groq")
    client = GroqClient(api_key="k", session=FakeSession([]))
    assert client.models == ["env/groq", "env2/groq"]

def test_groq_client_raises_groqerror_when_every_model_fails():
    session = FakeSession([FakeResponse(500, {})])
    client = GroqClient(models=["m/groq"], api_key="k", session=session)
    with pytest.raises(GroqError):
        client.complete("sys", "user")


# ---- FallbackClient --------------------------------------------------------

def test_fallback_client_returns_the_first_clients_result_on_success():
    primary = GroqClient(models=["m/groq"], api_key="k", session=FakeSession([ok_response("ok")]))
    client = FallbackClient([primary])
    assert client.complete("sys", "user") == "ok"

def test_fallback_client_tries_the_next_client_after_the_first_is_exhausted():
    primary = OpenRouterClient(models=["m/free"], api_key="k", session=FakeSession([FakeResponse(500, {})]))
    secondary = GroqClient(models=["m/groq"], api_key="k", session=FakeSession([ok_response("secours")]))
    client = FallbackClient([primary, secondary])
    assert client.complete("sys", "user") == "secours"

def test_fallback_client_raises_the_last_clients_error_when_all_fail():
    primary = OpenRouterClient(models=["m/free"], api_key="k", session=FakeSession([FakeResponse(500, {})]))
    secondary = GroqClient(models=["m/groq"], api_key="k", session=FakeSession([FakeResponse(500, {})]))
    client = FallbackClient([primary, secondary])
    with pytest.raises(GroqError):
        client.complete("sys", "user")

def test_fallback_client_requires_at_least_one_client():
    with pytest.raises(ValueError):
        FallbackClient([])

def test_complete_passes_the_usage_of_a_successful_call_to_on_usage():
    usage = {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}
    payload = {"choices": [{"message": {"content": "ok"}}], "usage": usage}
    seen = []
    session = FakeSession([FakeResponse(200, payload)])
    client = OpenRouterClient(models=["m"], api_key="k", session=session, on_usage=seen.append)
    assert client.complete("sys", "user") == "ok"
    assert seen == [usage]

def test_on_usage_is_only_called_for_the_successful_attempt():
    seen = []
    session = FakeSession([FakeResponse(500, {"usage": {"total_tokens": 1}}), ok_response("ok")])
    client = OpenRouterClient(models=["a", "b"], api_key="k", session=session, on_usage=seen.append)
    client.complete("sys", "user")
    assert seen == [None]  # ok_response ne contient pas d'usage

def test_a_failing_on_usage_callback_never_breaks_the_call():
    def boom(_usage):
        raise RuntimeError
    session = FakeSession([ok_response("ok")])
    client = OpenRouterClient(models=["m"], api_key="k", session=session, on_usage=boom)
    assert client.complete("sys", "user") == "ok"

def test_complete_reports_the_model_and_usage_to_on_call():
    usage = {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10}
    payload = {"model": "vendor/real-model", "choices": [{"message": {"content": "ok"}}], "usage": usage}
    seen = []
    session = FakeSession([FakeResponse(200, payload)])
    client = OpenRouterClient(models=["requested"], api_key="k", session=session,
                              on_call=lambda model, u: seen.append((model, u)))
    client.complete("sys", "user")
    assert seen == [("vendor/real-model", usage)]

def test_on_call_falls_back_to_the_requested_model_name():
    seen = []
    session = FakeSession([ok_response("ok")])
    client = OpenRouterClient(models=["requested"], api_key="k", session=session,
                              on_call=lambda model, u: seen.append(model))
    client.complete("sys", "user")
    assert seen == ["requested"]

def test_a_failing_on_call_callback_never_breaks_the_call():
    def boom(model, usage):
        raise RuntimeError
    session = FakeSession([ok_response("ok")])
    client = OpenRouterClient(models=["m"], api_key="k", session=session, on_call=boom)
    assert client.complete("sys", "user") == "ok"


# ---- Quota par minute (429 + retry-after) ----------------------------------
# Groq limite chaque modèle à 8000 jetons par minute. Sans attente, le client
# abandonnait au premier refus et le débat s'effondrait en deux secondes
# (chaque échec compte comme « je passe »).

def rate_limited(seconds):
    return FakeResponse(429, {}, headers={"retry-after": str(seconds)})

def test_rate_limited_models_are_retried_after_the_shortest_wait():
    session = FakeSession([rate_limited(6), rate_limited(3), ok_response("après attente")])
    waits = []
    client = GroqClient(models=["a", "b"], api_key="k", session=session, sleep=waits.append)
    assert client.complete("sys", "user") == "après attente"
    assert waits == [3.0]
    assert [r["json"]["model"] for r in session.requests] == ["a", "b", "a"]

def test_another_model_with_capacity_is_used_before_waiting():
    session = FakeSession([rate_limited(5), ok_response("b répond")])
    waits = []
    client = GroqClient(models=["a", "b"], api_key="k", session=session, sleep=waits.append)
    assert client.complete("sys", "user") == "b répond"
    assert waits == []

def test_a_daily_quota_is_not_waited_for():
    # retry-after de plusieurs minutes : quota du jour épuisé, inutile d'attendre.
    session = FakeSession([rate_limited(420)])
    waits = []
    client = GroqClient(models=["a"], api_key="k", session=session, sleep=waits.append)
    with pytest.raises(GroqError):
        client.complete("sys", "user")
    assert waits == []

def test_a_per_minute_quota_is_waited_for_even_beyond_ten_seconds():
    session = FakeSession([rate_limited(35), ok_response("ok")])
    waits = []
    client = GroqClient(models=["a"], api_key="k", session=session, sleep=waits.append)
    assert client.complete("sys", "user") == "ok"
    assert waits == [35.0]

def test_the_client_waits_only_once_per_call():
    session = FakeSession([rate_limited(2), rate_limited(2)])
    waits = []
    client = GroqClient(models=["a"], api_key="k", session=session, sleep=waits.append)
    with pytest.raises(GroqError):
        client.complete("sys", "user")
    assert waits == [2.0]


def test_clients_share_one_http_session_by_default():
    """QUAL-05 : chaque partie créait deux sessions HTTP jamais fermées."""
    assert GroqClient(api_key="k").session is OpenRouterClient(api_key="k").session
    assert GroqClient(api_key="k").session is GroqClient(api_key="k").session


# --- RGPD-03 : destinataires des données maîtrisés --------------------------

def test_openrouter_requests_refuse_data_collection():
    session = FakeSession([ok_response("ok")])
    OpenRouterClient(models=["m/free"], api_key="k", session=session).complete("sys", "user")
    assert session.requests[0]["json"]["provider"] == {"data_collection": "deny"}


def test_groq_requests_do_not_carry_openrouter_preferences():
    session = FakeSession([ok_response("ok")])
    GroqClient(models=["m"], api_key="k", session=session).complete("sys", "user")
    assert "provider" not in session.requests[0]["json"]


def test_openrouter_refuses_random_routers_even_when_configured(monkeypatch):
    monkeypatch.setenv("OPENROUTER_MODELS", "m/free,openrouter/free,openrouter/auto")
    assert OpenRouterClient(api_key="k", session=FakeSession([])).models == ["m/free"]


def test_shipped_configuration_does_not_use_the_random_router():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for name in ("render.yaml", ".env.example"):
        # Les lignes de liste de modèles sont celles qui citent un modèle « :free ».
        model_lines = [line for line in (root / name).read_text().splitlines()
                       if ":free" in line and not line.lstrip().startswith("#")]
        assert model_lines, name
        assert not any("openrouter/free" in line for line in model_lines), name


# --- COUT-01 : budget de jetons par partie --------------------------------------

from agents.client import (  # noqa: E402
    DEFAULT_TOKEN_BUDGET,
    BudgetedClient,
    LLMProviderError,
    TokenBudget,
    TokenBudgetExceeded,
)


class CountingClient:
    def __init__(self):
        self.calls = 0

    def complete(self, system_prompt, user_content):
        self.calls += 1
        return '{"message": null, "action": null}'


def test_token_budget_counts_total_tokens():
    budget = TokenBudget(limit=100)
    budget.record({"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40})
    budget.record({"total_tokens": 25})
    assert budget.used == 65
    assert not budget.exhausted


def test_token_budget_falls_back_to_prompt_plus_completion():
    budget = TokenBudget(limit=100)
    budget.record({"prompt_tokens": 30, "completion_tokens": 12})
    assert budget.used == 42


@pytest.mark.parametrize("usage", [None, "x", {"total_tokens": -5}, {"total_tokens": True}, {"total_tokens": 1.5}, {}])
def test_token_budget_ignores_malformed_usage(usage):
    budget = TokenBudget(limit=100)
    budget.record(usage)
    assert budget.used == 0


def test_token_budget_is_exhausted_at_the_limit():
    budget = TokenBudget(limit=50)
    budget.record({"total_tokens": 50})
    assert budget.exhausted


def test_budgeted_client_forwards_calls_while_budget_remains():
    inner = CountingClient()
    client = BudgetedClient(inner, TokenBudget(limit=100))
    client.complete("s", "u")
    assert inner.calls == 1


def test_budgeted_client_refuses_without_calling_the_provider_once_exhausted():
    inner = CountingClient()
    budget = TokenBudget(limit=10)
    budget.record({"total_tokens": 10})
    client = BudgetedClient(inner, budget)
    with pytest.raises(TokenBudgetExceeded):
        client.complete("s", "u")
    assert inner.calls == 0


def test_budget_exhaustion_is_not_reported_as_a_provider_outage():
    # Sinon AIHealth compterait un échec et afficherait « IA injoignables ».
    assert not issubclass(TokenBudgetExceeded, LLMProviderError)


def test_default_budget_leaves_room_for_a_normal_game():
    # Mesure du 9 déc. 2026 (cout_mesure_partie.py, 40 parties) : au plus ≈ 57 000
    # jetons d'entrée et 36 appels par partie avec le débat plafonné.
    assert DEFAULT_TOKEN_BUDGET >= 2 * 57_000


# --- COUT-02 : réponses bornées ------------------------------------------------

from agents.client import MAX_OUTPUT_TOKENS  # noqa: E402


def _ok_body(content='{"message": null, "action": null}', finish_reason="stop", usage=None):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
            "usage": usage or {"total_tokens": 10}}


@pytest.mark.parametrize("model, effort", [
    ("openai/gpt-oss-120b", "low"),
    ("openai/gpt-oss-20b", "low"),
    ("qwen/qwen3.8-27b", "none"),
    ("qwen/qwen3-32b", "none"),
])
def test_groq_requests_cap_output_and_minimise_reasoning(model, effort):
    session = FakeSession([FakeResponse(200, _ok_body())])
    GroqClient(models=[model], api_key="k", session=session).complete("s", "u")
    payload = session.requests[0]["json"]
    assert payload["max_completion_tokens"] == MAX_OUTPUT_TOKENS
    assert "max_tokens" not in payload  # déprécié chez Groq
    assert payload["reasoning_effort"] == effort


def test_groq_does_not_send_reasoning_effort_to_models_that_do_not_reason():
    session = FakeSession([FakeResponse(200, _ok_body())])
    GroqClient(models=["llama-3.3-70b-versatile"], api_key="k", session=session).complete("s", "u")
    payload = session.requests[0]["json"]
    assert payload["max_completion_tokens"] == MAX_OUTPUT_TOKENS
    assert "reasoning_effort" not in payload


def test_openrouter_requests_cap_output_and_disable_reasoning():
    session = FakeSession([FakeResponse(200, _ok_body())])
    OpenRouterClient(models=["google/gemma-4-31b-it:free"], api_key="k", session=session).complete("s", "u")
    payload = session.requests[0]["json"]
    assert payload["max_tokens"] == MAX_OUTPUT_TOKENS
    assert payload["reasoning"] == {"effort": "none"}
    assert payload["provider"] == {"data_collection": "deny"}  # préférence RGPD conservée


def test_cut_off_answer_is_counted_but_the_next_model_answers():
    seen_usage = []
    session = FakeSession([
        FakeResponse(200, _ok_body(content='{"message": "Je pense que', finish_reason="length",
                                   usage={"total_tokens": 400})),
        FakeResponse(200, _ok_body(content='{"message": "ok", "action": null}')),
    ])
    client = GroqClient(models=["openai/gpt-oss-20b", "qwen/qwen3.8-27b"], api_key="k",
                        session=session, on_usage=seen_usage.append)
    assert client.complete("s", "u") == '{"message": "ok", "action": null}'
    assert [u["total_tokens"] for u in seen_usage] == [400, 10]  # les jetons perdus sont comptés


def test_cut_off_answer_on_every_model_is_a_failure():
    session = FakeSession([FakeResponse(200, _ok_body(content='{"mess', finish_reason="length"))])
    with pytest.raises(GroqError):
        GroqClient(models=["openai/gpt-oss-20b"], api_key="k", session=session).complete("s", "u")


def test_cut_off_answer_is_shown_in_the_token_badge_and_logged(caplog):
    calls = []
    session = FakeSession([
        FakeResponse(200, _ok_body(content='{"message": "Je', finish_reason="length",
                                   usage={"completion_tokens": 400, "total_tokens": 1800})),
        FakeResponse(200, _ok_body()),
    ])
    client = GroqClient(models=["openai/gpt-oss-20b", "qwen/qwen3.8-27b"], api_key="k", session=session,
                        on_call=lambda model, usage: calls.append((model, usage["total_tokens"])))
    with caplog.at_level("WARNING", logger="agents.client"):
        client.complete("s", "u")
    assert calls == [("openai/gpt-oss-20b", 1800), ("qwen/qwen3.8-27b", 10)]
    assert len(caplog.records) == 1
    assert "openai/gpt-oss-20b" in caplog.text and "400" in caplog.text


# --- PERF-01 : échéance globale par tour d'IA -----------------------------------

from agents.client import (  # noqa: E402
    HTTP_TIMEOUT_S,
    TURN_DEADLINE_S,
    TurnDeadlineClient,
)


class SimClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class OutageSession:
    """Chaque requête consomme tout son délai puis échoue ; les modèles listés dans
    `rate_limited` répondent 429 immédiatement avec l'attente demandée."""

    def __init__(self, clock, rate_limited=None):
        self.clock, self.rate_limited, self.timeouts = clock, rate_limited or {}, []

    def post(self, url, json, headers, timeout):
        self.timeouts.append(timeout)
        if json["model"] in self.rate_limited:
            return FakeResponse(429, {}, headers={"retry-after": str(self.rate_limited[json["model"]])})
        self.clock.now += timeout
        raise requests.Timeout("simulé")


def _chain(clock, session):
    kw = dict(api_key="k", session=session, sleep=clock.sleep, clock=clock)
    groq = GroqClient(models=["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"], **kw)
    openrouter = OpenRouterClient(models=["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free"], **kw)
    return TurnDeadlineClient(FallbackClient([groq, openrouter], clock=clock), clock=clock)


def test_a_total_outage_cannot_block_a_turn_beyond_the_deadline():
    clock = SimClock()
    session = OutageSession(clock, rate_limited={"qwen/qwen3.8-27b": 60, "google/gemma-4-31b-it:free": 60})
    with pytest.raises(LLMProviderError):
        _chain(clock, session).complete("s", "u")
    assert clock.now <= TURN_DEADLINE_S  # avant PERF-01 : 210 s


def test_each_request_is_limited_by_the_http_timeout_and_the_remaining_time():
    clock = SimClock()
    session = OutageSession(clock)
    with pytest.raises(LLMProviderError):
        _chain(clock, session).complete("s", "u")
    assert session.timeouts == [HTTP_TIMEOUT_S, HTTP_TIMEOUT_S, TURN_DEADLINE_S - 2 * HTTP_TIMEOUT_S]
    assert HTTP_TIMEOUT_S == 8.0 and TURN_DEADLINE_S == 20.0


def test_rate_limit_wait_that_does_not_fit_is_skipped():
    clock = SimClock()
    session = FakeSession([FakeResponse(429, {}, headers={"retry-after": "30"})])
    slept = []
    client = GroqClient(models=["qwen/qwen3.8-27b"], api_key="k", session=session,
                        sleep=slept.append, clock=clock)
    with pytest.raises(GroqError):
        client.complete("s", "u", deadline=clock() + TURN_DEADLINE_S)
    assert slept == []  # on passe au fournisseur suivant au lieu d'attendre 30 s


def test_short_rate_limit_wait_that_fits_is_kept():
    # Intention d'origine conservée : quelques secondes de quota ne font pas passer le joueur.
    clock = SimClock()
    session = FakeSession([FakeResponse(429, {}, headers={"retry-after": "3"}),
                           ok_response('{"message": null, "action": null}')])
    client = GroqClient(models=["qwen/qwen3.8-27b"], api_key="k", session=session, sleep=clock.sleep, clock=clock)
    assert client.complete("s", "u", deadline=clock() + TURN_DEADLINE_S) == '{"message": null, "action": null}'
    assert clock.now == 3


def test_fallback_does_not_start_a_provider_once_the_deadline_is_reached():
    clock = SimClock()

    class Slow:
        def __init__(self):
            self.calls = 0

        def complete(self, system_prompt, user_content, deadline=None):
            self.calls += 1
            clock.now = deadline  # consomme tout le temps du tour
            raise GroqError("trop lent")

    first, second = Slow(), Slow()
    with pytest.raises(LLMProviderError):
        FallbackClient([first, second], clock=clock).complete("s", "u", deadline=clock() + TURN_DEADLINE_S)
    assert (first.calls, second.calls) == (1, 0)


# --- FON-05 : mode JSON demandé aux fournisseurs ---------------------------

@pytest.mark.parametrize("client_cls", [GroqClient, OpenRouterClient])
def test_requests_ask_for_json_mode(client_cls):
    session = FakeSession([FakeResponse(200, _ok_body())])
    client_cls(models=["m"], api_key="k", session=session).complete("s", "u")
    assert session.requests[0]["json"]["response_format"] == {"type": "json_object"}


def test_json_validation_refusal_is_logged_and_the_next_model_answers(caplog):
    refused = FakeResponse(400, {"error": {"code": "json_validate_failed", "message": "Failed to generate JSON"}})
    session = FakeSession([refused, FakeResponse(200, _ok_body())])
    client = GroqClient(models=["m1", "m2"], api_key="k", session=session)
    with caplog.at_level("WARNING", logger="agents.client"):
        assert client.complete("s", "u") == '{"message": null, "action": null}'
    assert "m1 n'a pas produit de JSON valide" in caplog.text


# --- COUT-05 : aucun appel sans clé ------------------------------------------

@pytest.mark.parametrize("client_cls", [GroqClient, OpenRouterClient])
@pytest.mark.parametrize("key", [None, "", "   "])
def test_client_without_key_fails_without_sending_anything(client_cls, key, monkeypatch):
    monkeypatch.delenv(client_cls.API_KEY_ENV_VAR, raising=False)
    session = FakeSession([])
    client = client_cls(models=["m"], api_key=key, session=session)
    assert not client.configured
    with pytest.raises(client_cls.ERROR_CLS):
        client.complete("s", "u")
    assert session.requests == []


def test_client_without_models_is_not_configured():
    assert not GroqClient(models=[], api_key="k").configured
    assert GroqClient(models=["m"], api_key=" k ").api_key == "k"


# --- QUAL-20 : configuration indépendante du .env, raison explicite --------------

@pytest.mark.parametrize(("client_cls", "kwargs", "expected"), [
    (GroqClient, {"models": ["m"], "api_key": None}, "GROQ_API_KEY vide"),
    (OpenRouterClient, {"models": ["m"], "api_key": ""}, "OPENROUTER_API_KEY vide"),
    (GroqClient, {"models": [], "api_key": "k"}, "aucun modèle utilisable dans GROQ_MODELS"),
    (OpenRouterClient, {"models": ["openrouter/free"], "api_key": "k"},
     "aucun modèle utilisable dans OPENROUTER_MODELS"),
    (OpenRouterClient, {"models": ["m"], "api_key": "k"}, None),
])
def test_missing_configuration_names_the_variable_to_fix(client_cls, kwargs, expected, monkeypatch):
    monkeypatch.delenv(client_cls.API_KEY_ENV_VAR, raising=False)
    client = client_cls(**kwargs)
    assert client.missing_configuration == expected
    assert client.configured is (expected is None)


@pytest.mark.parametrize("client_cls", [GroqClient, OpenRouterClient])
def test_key_alone_is_enough_to_configure_a_provider(client_cls, monkeypatch):
    monkeypatch.delenv(client_cls.MODELS_ENV_VAR, raising=False)
    client = client_cls(api_key="k")
    assert client.models == list(client_cls.DEFAULT_MODELS)
    assert client.configured


def test_openrouter_default_models_match_the_deployment_configuration():
    # Une seule liste de secours : render.yaml et .env.example disent la même chose que le code.
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    expected = ",".join(OpenRouterClient.DEFAULT_MODELS)
    assert OpenRouterClient.DEFAULT_MODELS
    env_example = re.search(r"^OPENROUTER_MODELS=(.*)$", (root / ".env.example").read_text(encoding="utf-8"), re.M)
    render = re.search(r"key: OPENROUTER_MODELS\n\s+value: (.*)$", (root / "render.yaml").read_text(encoding="utf-8"), re.M)
    assert env_example.group(1).strip() == expected
    assert render.group(1).strip() == expected


def test_message_of_a_refused_call_names_the_missing_variable(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(OpenRouterError, match="OPENROUTER_API_KEY vide"):
        OpenRouterClient(models=["m"], session=FakeSession([])).complete("s", "u")
