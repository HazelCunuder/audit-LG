import os
import random
import threading
import time

from django.test import SimpleTestCase

from agents.client import FallbackClient, GroqClient, LLMProviderError, OpenRouterClient
from engine.engine import GameEngine
from engine.models import Role
from game.providers import HumanProvider, RouterProvider, build_ai_provider, build_response

VOTE = {"kind": "vote", "allow_message": False, "targets": [{"id": "ia_1", "pseudo": "A"}]}


class BuildResponseTests(SimpleTestCase):
    def test_hateful_message_is_refused_before_reaching_the_ais(self):
        """SEC-07 : le formulaire est réaffiché avec une erreur."""
        pending = {"kind": "debate", "allow_message": True, "targets": []}
        resp, err = build_response(pending, {"message": "sale arabe"})
        self.assertIsNone(resp)
        self.assertIn("règles d'usage", err)

    def test_vote_ok(self):
        resp, err = build_response(VOTE, {"target": "ia_1"})
        self.assertIsNone(err)
        self.assertEqual(resp, {"message": None, "action": {"type": "day_vote", "target": "ia_1"}})

    def test_vote_target_outside_list_is_refused(self):
        resp, err = build_response(VOTE, {"target": "ia_9"})
        self.assertIsNone(resp)
        self.assertTrue(err)

    def test_wolf_can_talk_without_choosing_a_victim_yet(self):
        pending = {"kind": "wolf_kill", "allow_message": True, "targets": [{"id": "ia_1", "pseudo": "A"}]}
        resp, err = build_response(pending, {"message": "on prend qui ?"})
        self.assertIsNone(err)
        self.assertEqual(resp, {"message": "on prend qui ?", "action": None})

    def test_wolf_needs_a_target_or_a_message(self):
        pending = {"kind": "wolf_kill", "allow_message": True, "targets": [{"id": "ia_1", "pseudo": "A"}]}
        resp, err = build_response(pending, {"message": "  "})
        self.assertIsNone(resp)
        self.assertTrue(err)

    def test_wolf_target_outside_list_is_still_refused(self):
        pending = {"kind": "wolf_kill", "allow_message": True, "targets": [{"id": "ia_1", "pseudo": "A"}]}
        resp, err = build_response(pending, {"target": "ia_9", "message": "x"})
        self.assertIsNone(resp)
        self.assertTrue(err)

    def test_debate_message_is_cleaned_and_capped(self):
        pending = {"kind": "debate", "allow_message": True, "targets": []}
        resp, _ = build_response(pending, {"message": "  salut   à tous  " + "x" * 900})
        self.assertTrue(resp["message"].startswith("salut à tous"))
        self.assertLessEqual(len(resp["message"]), 500)
        self.assertIsNone(resp["action"])

    def test_human_message_is_cut_like_an_ai_message(self):
        # COUT-02 : même règle pour tous les joueurs, coupe à la dernière phrase complète.
        pending = {"kind": "debate", "allow_message": True, "targets": []}
        resp, _ = build_response(pending, {"message": "Benji ment depuis le début. " * 30})
        self.assertLessEqual(len(resp["message"]), 500)
        self.assertTrue(resp["message"].endswith("depuis le début."))

    def test_debate_empty_message_is_a_pass(self):
        pending = {"kind": "debate", "allow_message": True, "targets": []}
        resp, _ = build_response(pending, {"message": "   "})
        self.assertIsNone(resp["message"])

    def test_message_ignored_when_not_allowed(self):
        resp, _ = build_response(VOTE, {"target": "ia_1", "message": "hello"})
        self.assertIsNone(resp["message"])

    def test_witch_heal_accept_and_decline(self):
        pending = {"kind": "witch_heal", "allow_message": False, "targets": [], "victim_id": "ia_2", "can_accept": True}
        resp, _ = build_response(pending, {"accept": True})
        self.assertEqual(resp["action"], {"type": "witch_heal", "target": "ia_2"})
        resp, _ = build_response(pending, {"accept": False})
        self.assertIsNone(resp["action"])

    def test_witch_cannot_heal_herself(self):
        pending = {"kind": "witch_heal", "allow_message": False, "targets": [], "victim_id": "human", "can_accept": False}
        resp, err = build_response(pending, {"accept": True})
        self.assertIsNone(resp)
        self.assertTrue(err)

    def test_witch_poison_decline_needs_no_target(self):
        pending = {"kind": "witch_poison", "allow_message": False, "targets": [{"id": "ia_1", "pseudo": "A"}]}
        resp, err = build_response(pending, {"accept": False})
        self.assertIsNone(err)
        self.assertIsNone(resp["action"])


class HumanProviderTests(SimpleTestCase):
    def _ask_in_thread(self, human, key, results):
        t = threading.Thread(target=lambda: results.append(human.ask(key, dict(VOTE))))
        t.start()
        return t

    def _wait_pending(self, human):
        for _ in range(200):
            if human.pending:
                return human.pending
            time.sleep(0.01)
        self.fail("no pending request")

    def test_submit_unblocks_ask(self):
        human, results = HumanProvider(timeout_s=5), []
        t = self._ask_in_thread(human, ("k",), results)
        pending = self._wait_pending(human)
        self.assertIsNone(human.submit(pending["id"], {"target": "ia_1"}))
        t.join(2)
        self.assertEqual(results[0]["action"]["target"], "ia_1")
        self.assertIsNone(human.pending)

    def test_stale_request_id_is_refused(self):
        human, results = HumanProvider(timeout_s=5), []
        t = self._ask_in_thread(human, ("k",), results)
        self._wait_pending(human)
        self.assertTrue(human.submit("nope", {"target": "ia_1"}))
        human.cancel()
        t.join(2)

    def test_timeout_returns_none_then_skips_waiting_for_same_key(self):
        human = HumanProvider(timeout_s=0.1)
        self.assertIsNone(human.ask(("k",), dict(VOTE)))
        start = time.monotonic()
        self.assertIsNone(human.ask(("k",), dict(VOTE)))  # 2e tentative du vote : immédiat
        self.assertLess(time.monotonic() - start, 0.05)

    def test_cancel_unblocks_ask(self):
        human, results = HumanProvider(timeout_s=30), []
        t = self._ask_in_thread(human, ("k",), results)
        self._wait_pending(human)
        human.cancel()
        t.join(2)
        self.assertEqual(results, [None])


class _StubAI:
    def get_action(self, player_id, context):
        return {"message": None, "action": None}


class _RecordingHuman:
    def __init__(self):
        self.keys = []

    def ask(self, key, pending):
        self.keys.append(key)
        return None  # comme un délai dépassé


class HumanTurnKeyTests(SimpleTestCase):
    """Un délai dépassé ne doit faire sauter que la relance immédiate du vote,
    jamais les tours suivants du débat ou de la concertation des loups."""

    def _router(self, role):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto", role)
        human = _RecordingHuman()
        return RouterProvider(engine, _StubAI(), human, threading.Event()), human

    def test_each_debate_turn_gets_its_own_key(self):
        router, human = self._router(Role.VILLAGEOIS)
        for _ in range(2):
            router.get_action("human", {"phase": "jour_debat", "alive_players": [], "legal_action_types": []})
        self.assertNotEqual(human.keys[0], human.keys[1])

    def test_each_wolf_round_gets_its_own_key(self):
        router, human = self._router(Role.LOUP)
        ctx = {"phase": "nuit_loups", "alive_players": [], "known_wolf_ids": [],
               "legal_action_types": ["night_kill_target"]}
        router.get_action("human", ctx)
        router.get_action("human", ctx)
        self.assertNotEqual(human.keys[0], human.keys[1])

    def test_the_vote_retry_shares_the_key_so_it_is_skipped(self):
        router, human = self._router(Role.VILLAGEOIS)
        ctx = {"phase": "jour_vote", "alive_players": [], "legal_action_types": ["day_vote"]}
        router.get_action("human", ctx)
        router.get_action("human", ctx)
        self.assertEqual(human.keys[0], human.keys[1])


class RouterProviderTests(SimpleTestCase):
    """L'indicateur "X réfléchit" ne doit jamais trahir un rôle : la nuit,
    seuls les loups puis la sorcière sont appelés (jamais un villageois),
    donc nommer le joueur appelé la nuit révélerait son rôle à coup sûr.
    Le jour, tout le monde est appelé à chaque phase : nommer le joueur ne
    fuite rien."""

    def _ai_player_id(self, engine):
        return next(pid for pid, p in engine.state.players.items() if not p.is_human)

    def _router(self, engine, seen):
        return RouterProvider(
            engine, _StubAI(), human=None, stop=threading.Event(),
            on_thinking=lambda name: seen.append(name),
        )

    def test_night_calls_never_reveal_the_players_name(self):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        ai_player_id = self._ai_player_id(engine)
        seen = []
        router = self._router(engine, seen)

        router.get_action(ai_player_id, {"phase": "nuit_loups"})
        router.get_action(ai_player_id, {"phase": "nuit_sorciere"})

        self.assertEqual(seen, [])

    def test_day_calls_reveal_the_players_name(self):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        ai_player_id = self._ai_player_id(engine)
        pseudo = engine.state.players[ai_player_id].pseudo
        seen = []
        router = self._router(engine, seen)

        router.get_action(ai_player_id, {"phase": "jour_debat"})

        self.assertEqual(seen, [pseudo, None])


class AIHealthTests(SimpleTestCase):
    class _Client:
        def __init__(self, fail):
            self.fail = fail

        def complete(self, system_prompt, user_content):
            from agents.client import OpenRouterError

            if self.fail:
                raise OpenRouterError("boom")
            return "{}"

    def test_down_only_after_consecutive_failures_and_recovers(self):
        from agents.client import OpenRouterError
        from game.providers import AIHealth, MonitoredClient

        now = [0.0]
        health, client = AIHealth(), self._Client(fail=True)
        monitored = MonitoredClient(client, health, clock=lambda: now[0])
        with self.assertRaises(OpenRouterError):
            monitored.complete("s", "u")
        self.assertFalse(health.down)  # un seul échec : pas d'alerte
        with self.assertRaises(OpenRouterError):
            monitored.complete("s", "u")
        self.assertTrue(health.down)
        client.fail = False
        now[0] += AIHealth.COOLDOWN_S  # PERF-01 : nouvel essai après le délai du disjoncteur
        self.assertEqual(monitored.complete("s", "u"), "{}")
        self.assertFalse(health.down)  # un succès remet à zéro


class CircuitBreakerTests(SimpleTestCase):
    """PERF-01 : une fois l'IA jugée injoignable, les appels échouent tout de suite
    pendant AIHealth.COOLDOWN_S au lieu d'attendre chacun l'échéance du tour."""

    class _Counting:
        def __init__(self, fail=True):
            self.fail, self.calls = fail, 0

        def complete(self, system_prompt, user_content):
            from agents.client import GroqError
            self.calls += 1
            if self.fail:
                raise GroqError("panne")
            return "{}"

    def _monitored(self):
        from game.providers import AIHealth, MonitoredClient
        now = [0.0]
        health, inner = AIHealth(), self._Counting()
        return MonitoredClient(inner, health, clock=lambda: now[0]), health, inner, now

    def _fail(self, monitored, times):
        from agents.client import LLMProviderError
        for _ in range(times):
            with self.assertRaises(LLMProviderError):
                monitored.complete("s", "u")

    def test_calls_fail_fast_while_the_breaker_is_open(self):
        monitored, health, inner, now = self._monitored()
        self._fail(monitored, 2)
        self.assertTrue(health.down)
        self._fail(monitored, 8)  # 5 IA x 2 tentatives de vote, par exemple
        self.assertEqual(inner.calls, 2)  # aucun appel réseau pendant le délai

    def test_a_probe_call_is_made_after_the_cooldown(self):
        from game.providers import AIHealth
        monitored, health, inner, now = self._monitored()
        self._fail(monitored, 2)
        now[0] += AIHealth.COOLDOWN_S
        inner.fail = False
        self.assertEqual(monitored.complete("s", "u"), "{}")
        self.assertFalse(health.down)
        self.assertIsNone(health.retry_at)

    def test_a_failed_probe_rearms_the_breaker(self):
        from game.providers import AIHealth
        monitored, health, inner, now = self._monitored()
        self._fail(monitored, 2)
        now[0] += AIHealth.COOLDOWN_S
        self._fail(monitored, 1)  # appel d'essai, toujours en panne
        self._fail(monitored, 3)
        self.assertEqual(inner.calls, 3)
        self.assertEqual(health.retry_at, now[0] + AIHealth.COOLDOWN_S)

    def test_breaker_transitions_are_logged_once_each(self):
        from game.providers import AIHealth
        monitored, health, inner, now = self._monitored()
        with self.assertLogs("game.providers", level="INFO") as logs:
            self._fail(monitored, 2)  # ouverture
            self._fail(monitored, 5)  # échecs immédiats : pas de nouveau journal
            now[0] += AIHealth.COOLDOWN_S
            self._fail(monitored, 1)  # appel d'essai échoué
            now[0] += AIHealth.COOLDOWN_S
            inner.fail = False
            monitored.complete("s", "u")  # fermeture
        messages = [(r.levelname, r.getMessage().split(" :")[0]) for r in logs.records]
        self.assertEqual(messages, [
            ("ERROR", "Disjoncteur ouvert"),  # alerte de l'exploitant (QUAL-01)
            ("WARNING", "Appel d'essai échoué"),
            ("WARNING", "IA de nouveau joignable"),
        ])

    def test_a_single_failure_is_not_logged(self):
        monitored, health, inner, now = self._monitored()
        with self.assertNoLogs("game.providers", level="INFO"):
            self._fail(monitored, 1)

    def test_budget_exhaustion_does_not_trip_the_breaker(self):
        from agents.client import BudgetedClient, TokenBudget, TokenBudgetExceeded
        from game.providers import AIHealth, MonitoredClient
        budget = TokenBudget(limit=1)
        budget.record({"total_tokens": 1})
        health = AIHealth()
        monitored = MonitoredClient(BudgetedClient(self._Counting(fail=False), budget), health)
        for _ in range(3):
            with self.assertRaises(TokenBudgetExceeded):
                monitored.complete("s", "u")
        self.assertIsNone(health.retry_at)
        self.assertFalse(health.down)

    def test_production_chain_has_a_turn_deadline(self):
        from agents.client import TURN_DEADLINE_S, TurnDeadlineClient
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        deadline = build_ai_provider(engine.state, fake=False).ai._client._client._client
        self.assertIsInstance(deadline, TurnDeadlineClient)
        self.assertEqual(deadline.seconds, TURN_DEADLINE_S)


def provider_env(groq="", openrouter="", groq_models="groq/m", openrouter_models="openrouter/m:free"):
    """Environnement complet des fournisseurs d'IA pour un test (QUAL-20).

    Clés **et** listes de modèles sont toujours fixées : le résultat ne dépend ni du
    .env du poste ni des valeurs par défaut des clients, sauf quand un test passe
    explicitement une liste vide pour vérifier ces valeurs par défaut."""
    from unittest import mock
    return mock.patch.dict(os.environ, {
        "GROQ_API_KEY": groq, "GROQ_MODELS": groq_models,
        "OPENROUTER_API_KEY": openrouter, "OPENROUTER_MODELS": openrouter_models,
    })


class BuildAIProviderTests(SimpleTestCase):
    """Groq en premier, OpenRouter en secours ; seuls les fournisseurs dont la clé
    est renseignée sont appelés (COUT-05)."""

    def _state(self):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        return engine.state

    def _chain(self, **env):
        with provider_env(**env):
            provider = build_ai_provider(self._state(), fake=False)
        return provider.ai._client._client._client._client  # Monitored → Budgeted → Deadline → fournisseurs

    def test_both_keys_put_groq_first_and_openrouter_as_fallback(self):
        chain = self._chain(groq="g", openrouter="o")
        self.assertIsInstance(chain, FallbackClient)
        self.assertIsInstance(chain.clients[0], GroqClient)
        self.assertIsInstance(chain.clients[1], OpenRouterClient)
        self.assertEqual(chain.clients[1].models, ["openrouter/m:free"])

    def test_groq_key_only_never_falls_back_to_a_keyless_openrouter(self):
        self.assertIsInstance(self._chain(groq="g"), GroqClient)

    def test_openrouter_key_only_uses_openrouter_alone(self):
        self.assertIsInstance(self._chain(openrouter="o"), OpenRouterClient)

    def test_openrouter_key_without_model_list_uses_the_default_models(self):
        # QUAL-20 : une clé seule suffit, comme pour Groq (en CI, la variable n'existe pas).
        chain = self._chain(openrouter="o", openrouter_models="")
        self.assertIsInstance(chain, OpenRouterClient)
        self.assertEqual(chain.models, list(OpenRouterClient.DEFAULT_MODELS))

    def test_blank_key_counts_as_missing(self):
        # « OPENROUTER_API_KEY= » tel que dans .env.example.
        self.assertIsInstance(self._chain(groq="g", openrouter="   "), GroqClient)

    def test_no_key_at_all_fails_each_turn_without_any_request(self):
        sent = []

        class NoNetwork:
            def post(self, *args, **kwargs):
                sent.append(args)
                raise AssertionError("aucune requête ne doit partir sans clé")

        with self.assertLogs("game.providers", level="ERROR") as logs:
            chain = self._chain()
        self.assertIn("Aucun fournisseur d'IA utilisable (Groq : GROQ_API_KEY vide ; "
                      "OpenRouter : OPENROUTER_API_KEY vide)", logs.output[0])
        chain.session = NoNetwork()
        with self.assertRaises(LLMProviderError):
            chain.complete("s", "u")
        self.assertEqual(sent, [])


class AIProviderKeysCheckTests(SimpleTestCase):
    """COUT-05 : l'absence de tout fournisseur utilisable est signalée au démarrage en
    développement, et fait échouer le build de production. QUAL-20 : le message nomme
    la variable à corriger."""

    def _messages(self, check, fake=False, debug=False, **env):
        with provider_env(**env), self.settings(FAKE_AI=fake, DEBUG=debug):
            return [(message.id, message.msg) for message in check(None)]

    def _ids(self, check, **kwargs):
        return [message_id for message_id, _ in self._messages(check, **kwargs)]

    def test_development_warns_when_no_provider_key_is_set(self):
        from game.checks import ai_provider_keys_check
        self.assertEqual(self._ids(ai_provider_keys_check, debug=True), ["game.W001"])
        # Hors DEBUG (tests, CI) : pas d'avertissement, le contrôle de déploiement prend le relais.
        self.assertEqual(self._ids(ai_provider_keys_check, debug=False), [])

    def test_deploy_fails_when_no_provider_key_is_set(self):
        from game.checks import ai_provider_keys_deploy_check
        self.assertEqual(self._messages(ai_provider_keys_deploy_check), [(
            "game.E002",
            "Aucun fournisseur d'IA utilisable (Groq : GROQ_API_KEY vide ; OpenRouter : OPENROUTER_API_KEY vide).",
        )])

    def test_message_names_a_missing_model_list_rather_than_an_empty_key(self):
        # Seuls des routeurs refusés (RGPD-03) : la clé est là, c'est la liste de modèles qui manque.
        from game.checks import ai_provider_keys_deploy_check
        messages = self._messages(ai_provider_keys_deploy_check, openrouter="o", openrouter_models="openrouter/free")
        self.assertEqual(messages, [(
            "game.E002",
            "Aucun fournisseur d'IA utilisable (Groq : GROQ_API_KEY vide ; "
            "OpenRouter : aucun modèle utilisable dans OPENROUTER_MODELS).",
        )])

    def test_silent_with_one_key_or_with_the_scripted_ai(self):
        from game.checks import ai_provider_keys_check, ai_provider_keys_deploy_check
        for check in (ai_provider_keys_check, ai_provider_keys_deploy_check):
            self.assertEqual(self._ids(check, groq="g", debug=True), [])
            self.assertEqual(self._ids(check, openrouter="o", debug=True), [])
            self.assertEqual(self._ids(check, openrouter="o", openrouter_models="", debug=True), [])
            self.assertEqual(self._ids(check, fake=True, debug=True), [])


class TokenBudgetWiringTests(SimpleTestCase):
    """COUT-01 : chaque partie a son budget de jetons ; une fois épuisé, les IA
    passent leur tour sans appel réseau, sans allumer « IA injoignables », et
    l'exploitant en est averti une fois dans les journaux."""

    def _state(self):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        return engine.state

    def _exhausted_provider(self, state, health):
        provider = build_ai_provider(state, fake=False, health=health, token_budget=100)
        budgeted = provider.ai._client._client

        class MustNotBeCalled:
            def complete(self, system_prompt, user_content):
                raise AssertionError("aucun appel ne doit partir une fois le budget épuisé")

        budgeted._client = MustNotBeCalled()
        budgeted.budget.record({"total_tokens": 100})
        return provider

    def test_budget_is_given_by_the_caller(self):
        from agents.client import BudgetedClient
        provider = build_ai_provider(self._state(), fake=False, token_budget=1234)
        self.assertIsInstance(provider.ai._client._client, BudgetedClient)
        self.assertEqual(provider.ai._client._client.budget.limit, 1234)

    def test_default_budget_when_none_is_given(self):
        from agents.client import DEFAULT_TOKEN_BUDGET
        provider = build_ai_provider(self._state(), fake=False)
        self.assertEqual(provider.ai._client._client.budget.limit, DEFAULT_TOKEN_BUDGET)

    def test_each_game_gets_its_own_budget(self):
        first = build_ai_provider(self._state(), fake=False).ai._client._client.budget
        second = build_ai_provider(self._state(), fake=False).ai._client._client.budget
        self.assertIsNot(first, second)

    def test_exhausted_budget_makes_ai_pass_without_calling_the_provider_nor_alerting(self):
        from engine.context import build_context
        from game.providers import AIHealth
        health = AIHealth()
        state = self._state()
        provider = self._exhausted_provider(state, health)
        ai_id = next(pid for pid, p in state.players.items() if not p.is_human)
        for _ in range(3):
            self.assertIsNone(provider.get_action(ai_id, build_context(state, state.get(ai_id), [])))
        self.assertFalse(health.down)
        self.assertTrue(health.budget_exhausted)
        self.assertEqual(health.consecutive_failures, 0)

    def test_monitored_client_flags_and_logs_budget_exhaustion_once(self):
        from agents.client import BudgetedClient, TokenBudget, TokenBudgetExceeded
        from game.providers import AIHealth, MonitoredClient

        class Ok:
            def complete(self, system_prompt, user_content):
                return "{}"

        health = AIHealth()
        budget = TokenBudget(limit=10)
        client = MonitoredClient(BudgetedClient(Ok(), budget), health)
        client.complete("s", "u")
        self.assertFalse(health.budget_exhausted)
        budget.record({"total_tokens": 10})
        with self.assertLogs("game.providers", level="WARNING") as logs:
            for _ in range(3):
                with self.assertRaises(TokenBudgetExceeded):
                    client.complete("s", "u")
        self.assertEqual(len(logs.records), 1)
        self.assertIn("10 jetons", logs.output[0])
        self.assertTrue(health.budget_exhausted)
        self.assertFalse(health.down)

    def test_usage_reported_by_the_api_feeds_both_the_budget_and_the_cost_tracker(self):
        seen = []
        provider = build_ai_provider(self._state(), fake=False, on_usage=seen.append)
        budgeted = provider.ai._client._client
        chain = budgeted._client._client  # sous l'échéance du tour (PERF-01)
        openrouter = chain if not hasattr(chain, "clients") else chain.clients[-1]
        openrouter.on_usage({"prompt_tokens": 30, "completion_tokens": 12, "total_tokens": 42})
        self.assertEqual(budgeted.budget.used, 42)
        self.assertEqual(seen, [{"prompt_tokens": 30, "completion_tokens": 12, "total_tokens": 42}])

    def test_router_records_when_the_budget_ran_out(self):
        from engine.context import build_context
        from engine.models import Phase
        from game.providers import AIHealth
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        state = engine.state
        health = AIHealth()
        ai = self._exhausted_provider(state, health)
        router = RouterProvider(engine, ai, HumanProvider(1), threading.Event(), health=health)
        witch_like = next(pid for pid, p in state.players.items() if not p.is_human)
        state.phase, state.cycle = Phase.NUIT_SORCIERE, 2
        router.get_action(witch_like, build_context(state, state.get(witch_like), []))
        self.assertEqual(health.budget_exhausted_at, (2, "nuit_sorciere"))
        state.phase, state.cycle = Phase.JOUR_DEBAT, 2
        router.get_action(witch_like, build_context(state, state.get(witch_like), []))
        self.assertEqual(health.budget_exhausted_at, (2, "nuit_sorciere"))  # premier refus seulement


class DebateReplyPromptTests(SimpleTestCase):
    """COUT-01 : le dernier tour de l'humain est présenté comme un droit de réponse."""

    def _prompt(self, debate_round, max_rounds):
        from engine.context import build_context
        from engine.models import Phase
        from game.providers import describe_request
        engine = GameEngine(rng=random.Random(1))
        state = engine.start("Umberto")
        state.phase, state.debate_round, state.debate_max_rounds = Phase.JOUR_DEBAT, debate_round, max_rounds
        human = state.get("human")
        return describe_request(state, human, build_context(state, human, []))["prompt"]

    def test_regular_turn(self):
        self.assertEqual(self._prompt(1, 2), "C'est ton tour de parler au village.")

    def test_right_of_reply(self):
        self.assertEqual(self._prompt(3, 2), "Droit de réponse : dernier mot avant le vote.")


class AIHealthWithFallbackTests(SimpleTestCase):
    def test_failure_of_the_whole_groq_then_openrouter_chain_counts_as_down(self):
        from agents.client import FallbackClient, GroqError, LLMProviderError, OpenRouterError
        from game.providers import AIHealth, MonitoredClient

        class Failing:
            def __init__(self, error):
                self.error = error

            def complete(self, system_prompt, user_content):
                raise self.error("boom")

        health = AIHealth()
        chain = MonitoredClient(FallbackClient([Failing(GroqError), Failing(OpenRouterError)]), health)
        for _ in range(2):
            with self.assertRaises(LLMProviderError):
                chain.complete("s", "u")
        self.assertTrue(health.down)


class HumanInactivityTests(SimpleTestCase):
    """SEC-02 : délais dépassés d'affilée -> joueur considéré comme parti."""

    def test_on_inactive_called_after_n_consecutive_timeouts(self):
        calls = []
        human = HumanProvider(0.01, max_consecutive_timeouts=2, on_inactive=lambda: calls.append(1))
        human.ask(("k", 1), dict(VOTE))
        self.assertEqual(calls, [])
        human.ask(("k", 2), dict(VOTE))
        self.assertEqual(calls, [1])

    def test_an_answer_resets_the_count(self):
        calls = []
        human = HumanProvider(1, max_consecutive_timeouts=2, on_inactive=lambda: calls.append(1))
        human.timeout_s = 0.01
        human.ask(("k", 1), dict(VOTE))
        human.timeout_s = 1

        def answer():
            while human.pending is None:
                time.sleep(0.005)
            human.submit(human.pending["id"], {"target": "ia_1"})

        t = threading.Thread(target=answer)
        t.start()
        self.assertIsNotNone(human.ask(("k", 2), dict(VOTE)))
        t.join()
        self.assertEqual(human.consecutive_timeouts, 0)
        human.timeout_s = 0.01
        human.ask(("k", 3), dict(VOTE))
        self.assertEqual(calls, [])

    def test_disabled_by_default(self):
        human = HumanProvider(0.01)
        for i in range(5):
            human.ask(("k", i), dict(VOTE))
        self.assertEqual(human.consecutive_timeouts, 5)  # compté, mais aucun abandon demandé


class MalformedAnswerTests(SimpleTestCase):
    """SEC-08 : une saisie mal formée renvoie une erreur, jamais une exception."""

    def test_non_string_targets_are_refused(self):
        for target in (["ia_1"], {"id": "ia_1"}, 1, 1.5, True):
            response, error = build_response(dict(VOTE), {"target": target})
            self.assertIsNone(response, target)
            self.assertEqual(error, "Choisis une cible dans la liste.")

    def test_valid_target_still_accepted(self):
        response, error = build_response(dict(VOTE), {"target": "ia_1"})
        self.assertIsNone(error)
        self.assertEqual(response["action"], {"type": "day_vote", "target": "ia_1"})


class AIDownAlertTests(SimpleTestCase):
    """QUAL-01 : une seule alerte quand l'IA devient injoignable, sans contenu de prompt."""

    def test_error_logged_once_when_ai_goes_down_then_recovery_logged(self):
        from agents.client import LLMProviderError
        from game.providers import AIHealth, MonitoredClient

        class Flaky:
            fail = True

            def complete(self, system_prompt, user_content):
                if self.fail:
                    raise LLMProviderError("tous les modèles ont échoué")
                return "{}"

        inner, health = Flaky(), AIHealth()
        now = [0.0]
        client = MonitoredClient(inner, health, clock=lambda: now[0])
        with self.assertLogs("game.providers", "WARNING") as logs:
            for _ in range(4):
                with self.assertRaises(LLMProviderError):
                    client.complete("prompt système secret", "message du joueur")
            inner.fail = False
            # Disjoncteur ouvert (PERF-01) : l'IA n'est rappelée qu'après le délai d'attente.
            now[0] += AIHealth.COOLDOWN_S
            client.complete("prompt système secret", "message du joueur")
        errors = [line for line in logs.output if line.startswith("ERROR")]
        self.assertEqual(len(errors), 1)  # une alerte au passage à « injoignable », pas à chaque échec
        self.assertTrue(any(line.startswith("WARNING") and "de nouveau joignable" in line for line in logs.output))
        self.assertNotIn("secret", "\n".join(logs.output))
        self.assertNotIn("joueur", "\n".join(logs.output))


DEBATE_CONTEXT = {"phase": "jour_debat", "alive_players": [], "legal_action_types": []}


class DebateTimeLimitTests(SimpleTestCase):
    """FON-04 : un tour humain ne prolonge pas le débat au-delà de sa durée annoncée."""

    class _Human:
        def __init__(self):
            self.calls = []

        def ask(self, key, pending, timeout_s=None):
            self.calls.append(timeout_s)  # renvoie None, comme un délai dépassé

    def _router(self, time_left):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto", Role.VILLAGEOIS)
        human = self._Human()
        router = RouterProvider(engine, _StubAI(), human, threading.Event(), debate_time_left=lambda: time_left)
        return router, human


    def test_debate_turn_is_capped_to_the_remaining_time(self):
        router, human = self._router(12.5)
        router.get_action("human", dict(DEBATE_CONTEXT))
        self.assertEqual(human.calls, [12.5])

    def test_no_turn_when_the_debate_is_almost_over(self):
        router, human = self._router(0.4)
        self.assertIsNone(router.get_action("human", dict(DEBATE_CONTEXT)))
        self.assertEqual(human.calls, [])

    def test_vote_is_not_capped(self):
        router, human = self._router(0.4)
        router.get_action("human", {"phase": "jour_vote", "alive_players": [], "legal_action_types": ["day_vote"]})
        self.assertEqual(human.calls, [None])

    def test_shortened_timeout_is_applied_and_shown_to_the_player(self):
        human = HumanProvider(30)
        seen = []
        human._on_change = lambda: seen.append(human.pending)
        start = time.monotonic()
        human.ask(("k",), dict(VOTE), timeout_s=0.2)
        self.assertLess(time.monotonic() - start, 2)
        self.assertLess(seen[0]["deadline"] - time.time(), 1)  # compte à rebours affiché = temps restant

    def test_timeout_cut_by_the_end_of_the_debate_is_not_inactivity(self):
        calls = []
        human = HumanProvider(30, max_consecutive_timeouts=1, on_inactive=lambda: calls.append(1))
        human.ask(("k", 1), dict(VOTE), timeout_s=0.01)
        self.assertEqual(human.consecutive_timeouts, 0)
        self.assertEqual(calls, [])
