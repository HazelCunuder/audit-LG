import random
import threading
import time

from django.test import SimpleTestCase

from agents.client import FallbackClient, GroqClient, OpenRouterClient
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

        health, client = AIHealth(), self._Client(fail=True)
        monitored = MonitoredClient(client, health)
        with self.assertRaises(OpenRouterError):
            monitored.complete("s", "u")
        self.assertFalse(health.down)  # un seul échec : pas d'alerte
        with self.assertRaises(OpenRouterError):
            monitored.complete("s", "u")
        self.assertTrue(health.down)
        client.fail = False
        self.assertEqual(monitored.complete("s", "u"), "{}")
        self.assertFalse(health.down)  # un succès remet à zéro


class BuildAIProviderTests(SimpleTestCase):
    """Avec une clé Groq, Groq passe en premier et OpenRouter sert de secours ;
    sans clé Groq, OpenRouter seul (inutile de tenter Groq à chaque appel)."""

    def _state(self):
        engine = GameEngine(rng=random.Random(1))
        engine.start("Umberto")
        return engine.state

    def test_no_groq_key_uses_a_plain_openrouter_client(self):
        import os
        old = os.environ.pop("GROQ_API_KEY", None)
        try:
            provider = build_ai_provider(self._state(), fake=False)
            self.assertIsInstance(provider.ai._client._client, OpenRouterClient)
        finally:
            if old is not None:
                os.environ["GROQ_API_KEY"] = old

    def test_groq_key_configured_puts_groq_first_and_openrouter_as_fallback(self):
        import os
        old = os.environ.get("GROQ_API_KEY")
        os.environ["GROQ_API_KEY"] = "k"
        try:
            provider = build_ai_provider(self._state(), fake=False)
            self.assertIsInstance(provider.ai._client._client, FallbackClient)
            self.assertIsInstance(provider.ai._client._client.clients[0], GroqClient)
            self.assertIsInstance(provider.ai._client._client.clients[1], OpenRouterClient)
        finally:
            if old is None:
                os.environ.pop("GROQ_API_KEY", None)
            else:
                os.environ["GROQ_API_KEY"] = old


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
        client = MonitoredClient(inner, health)
        with self.assertLogs("game.providers", "WARNING") as logs:
            for _ in range(4):
                with self.assertRaises(LLMProviderError):
                    client.complete("prompt système secret", "message du joueur")
            inner.fail = False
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
