"""PERF-02 : l'échéance de 20 s vaut pour le tour entier et pour chaque requête HTTP entière.

Avant, chaque appel avait ses 20 s : une relance (vote invalide, message de loup
refusé) doublait le tour, jusqu'à 39 s pour un vote. Et le délai de `requests`
ne portait que sur chaque lecture : une réponse envoyée au compte-gouttes tenait
40 s pour un délai annoncé de 8 s.
"""

import gzip
import json
import logging
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from agents.client import (
    MIN_REQUEST_S,
    LLMProviderError,
    TurnDeadlineClient,
    TurnDeadlineExceeded,
    _BoundedSession,
    ai_turn,
)
from agents.provider import AIActionProvider
from engine import day
from engine.context import build_context
from engine.models import Phase, Role
from engine.provider import request_with_retry
from engine.roster import new_game
from game.providers import AIHealth, MonitoredClient


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class Slow:
    """Faux fournisseur : chaque appel consomme `latency` secondes (sans dépasser l'échéance)."""

    def __init__(self, clock, latency, replies):
        self.clock, self.latency, self.replies, self.deadlines = clock, latency, list(replies), []

    def complete(self, system_prompt, user_content, deadline=None):
        self.deadlines.append(deadline)
        self.clock.now += min(self.latency, deadline - self.clock.now)
        return self.replies.pop(0)


# --- Échéance partagée par les appels d'un même tour ----------------------------

def test_calls_of_the_same_turn_share_one_deadline():
    clock = Clock()
    inner = Slow(clock, 5, ["a", "b"])
    client = TurnDeadlineClient(inner, seconds=20, clock=clock)
    with ai_turn("tour-1"):
        client.complete("s", "u")
        client.complete("s", "u")
    assert inner.deadlines == [20, 20]


def test_each_turn_and_each_undeclared_call_gets_its_own_deadline():
    clock = Clock()
    inner = Slow(clock, 5, ["a", "b", "c", "d"])
    client = TurnDeadlineClient(inner, seconds=20, clock=clock)
    with ai_turn("tour-1"):
        client.complete("s", "u")
    with ai_turn("tour-2"):
        client.complete("s", "u")
    client.complete("s", "u")
    client.complete("s", "u")
    assert inner.deadlines == [20, 25, 30, 35]


def test_a_turn_without_time_left_sends_nothing():
    clock = Clock()
    inner = Slow(clock, 20 - MIN_REQUEST_S / 2, ["a", "b"])
    client = TurnDeadlineClient(inner, seconds=20, clock=clock)
    with ai_turn("tour-1"):
        client.complete("s", "u")
        with pytest.raises(TurnDeadlineExceeded):
            client.complete("s", "u")
    assert len(inner.deadlines) == 1


def test_a_retry_right_after_the_deadline_does_not_get_a_fresh_one():
    # Le ménage des tours finis ne doit pas offrir 20 s neuves à une relance tardive.
    clock = Clock()
    inner = Slow(clock, 20, ["a"])
    client = TurnDeadlineClient(inner, seconds=20, clock=clock)
    with ai_turn("tour-1"):
        client.complete("s", "u")
        clock.now += 1
        with pytest.raises(TurnDeadlineExceeded):
            client.complete("s", "u")


def test_finished_turns_are_forgotten():
    clock = Clock()
    client = TurnDeadlineClient(Slow(clock, 1, ["a"] * 50), seconds=20, clock=clock)
    for turn in range(50):
        with ai_turn(turn):
            client.complete("s", "u")
        clock.now += 1
    assert len(client._deadlines) <= 41  # tours des 40 dernières secondes au plus


def test_running_out_of_time_is_not_a_provider_failure():
    # Ni « IA injoignables » ni disjoncteur pour un tour simplement écoulé.
    clock = Clock()
    health = AIHealth()
    chain = MonitoredClient(TurnDeadlineClient(Slow(clock, 20, ["a"]), seconds=20, clock=clock), health, clock=clock)
    with ai_turn("tour-1"):
        chain.complete("s", "u")
        for _ in range(3):
            with pytest.raises(TurnDeadlineExceeded):
                chain.complete("s", "u")
    assert health.consecutive_failures == 0 and not health.down and health.retry_at is None


def test_all_attempts_of_an_engine_retry_carry_the_same_turn():
    seen = []

    class Recorder:
        def get_action(self, player_id, context):
            seen.append(context.get("turn_id"))
            return None

    request_with_retry(Recorder(), "ia_1", {"phase": "jour_vote"}, attempts=2)
    request_with_retry(Recorder(), "ia_1", {"phase": "jour_vote"}, attempts=2)
    assert seen[0] == seen[1] and seen[2] == seen[3]
    assert seen[0] != seen[2] and None not in seen


# --- Effets en jeu, chaîne de production ----------------------------------------

def _ai(state, client):
    ia = {k: p for k, p in state.players.items() if not p.is_human}
    provider = AIActionProvider(client, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                                {k: p.personality for k, p in ia.items()})
    provider.set_player_name("human", "Camille")
    return provider


def test_an_invalid_vote_retry_cannot_double_the_turn():
    """La preuve du contre-audit (perf_tour_complet.py) : vote invalide après 19,5 s."""
    clock = Clock()
    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    state.phase = Phase.JOUR_VOTE
    invalid = json.dumps({"message": None, "action": {"type": "day_vote", "target": "personne"}})
    inner = Slow(clock, 19.5, [invalid] * 20)
    ai = _ai(state, MonitoredClient(TurnDeadlineClient(inner, clock=clock), AIHealth(), clock=clock))
    per_player = {}

    class Router:
        def get_action(self, pid, ctx):
            if pid == "human":
                return {"message": None, "action": {"type": "day_vote", "target": "ia_1"}}
            start = clock.now
            response = ai.get_action(pid, ctx)
            per_player[pid] = per_player.get(pid, 0) + clock.now - start
            return response

    votes, fallback = day.collect_votes(state, Router(), rng=random.Random(0))
    assert max(per_player.values()) <= 20  # 39 s avant
    assert len(inner.deadlines) == 5  # une seule tentative par IA : la relance n'avait plus le temps
    assert len(votes) == 6 and len(fallback) == 5  # le vote reste obligatoire, attribué d'office


def test_a_fast_invalid_vote_still_gets_its_retry():
    clock = Clock()
    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    state.phase = Phase.JOUR_VOTE
    voter = next(p for p in state.players.values() if not p.is_human)
    invalid = json.dumps({"message": None, "action": {"type": "day_vote", "target": "personne"}})
    valid = json.dumps({"message": None, "action": {"type": "day_vote", "target": "human"}})
    inner = Slow(clock, 2, [invalid, valid])
    ai = _ai(state, TurnDeadlineClient(inner, clock=clock))
    context = build_context(state, voter, ["day_vote"])
    response = request_with_retry(ai, voter.id, context, attempts=2,
                                  error_for=lambda r: day.vote_error(state, voter.id, r))
    assert response["action"]["target"] == "human"
    assert inner.deadlines == [20, 20]  # même tour, même échéance


def test_a_leaking_wolf_retry_shares_the_debate_turn(caplog):
    clock = Clock()
    state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
    state.phase, state.cycle = Phase.JOUR_DEBAT, 2
    wolf = next(p for p in state.players.values() if p.role == Role.LOUP and not p.is_human)
    leak = json.dumps({"message": "Cette nuit dans l'antre, on a choisi notre victime.", "action": None})
    inner = Slow(clock, 19.5, [leak, json.dumps({"message": "Ines se tait.", "action": None})])
    ai = _ai(state, TurnDeadlineClient(inner, clock=clock))
    with caplog.at_level(logging.WARNING, logger="agents.provider"):
        response = ai.get_action(wolf.id, build_context(state, wolf, []))
    assert clock.now <= 20  # 39 s avant
    assert response == {"message": None, "action": None}  # le message qui fuit n'est jamais publié
    assert any("sans réponse exploitable" in r.getMessage() for r in caplog.records)


# --- Durée totale d'une requête HTTP --------------------------------------------

BODY = json.dumps({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}).encode()


def _server(drip_s=0.0, gzipped=False, keep_alive=False):
    payload = gzip.compress(BODY) if gzipped else BODY

    class Handler(BaseHTTPRequestHandler):
        # HTTP/1.1 : connexion gardée ouverte, comme chez Groq ; HTTP/1.0 : fermée après la réponse.
        protocol_version = "HTTP/1.1" if keep_alive else "HTTP/1.0"

        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            if gzipped:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            try:
                for i in range(len(payload)):  # un octet à la fois
                    self.wfile.write(payload[i:i + 1])
                    self.wfile.flush()
                    time.sleep(drip_s)
            except (BrokenPipeError, ConnectionResetError):
                pass  # le client a abandonné : c'est attendu

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


@pytest.mark.parametrize("keep_alive", [False, True])
def test_a_response_sent_drop_by_drop_is_cut_at_the_total_timeout(keep_alive):
    server, url = _server(drip_s=0.2, keep_alive=keep_alive)  # chaque octet arrive bien avant le délai de lecture
    try:
        start = time.monotonic()
        with pytest.raises(requests.Timeout):
            _BoundedSession().post(url, json={}, timeout=1.0)
        assert time.monotonic() - start < 1.5  # 14 s sans la borne totale
    finally:
        server.shutdown()


@pytest.mark.parametrize("keep_alive", [False, True])
def test_the_last_read_is_cut_at_the_total_timeout_too(keep_alive):
    # Un octet toutes les 0,9 s, borne à 1 s : la lecture commencée à 0,9 s ne doit
    # pas attendre l'octet suivant (1,8 s) ; son délai est ramené au temps restant.
    server, url = _server(drip_s=0.9, keep_alive=keep_alive)
    try:
        start = time.monotonic()
        with pytest.raises(requests.Timeout):
            _BoundedSession().post(url, json={}, timeout=1.0)
        assert time.monotonic() - start < 1.5
    finally:
        server.shutdown()


@pytest.mark.parametrize("gzipped", [False, True])
@pytest.mark.parametrize("keep_alive", [False, True])
def test_a_normal_response_is_read_whole(gzipped, keep_alive):
    server, url = _server(gzipped=gzipped, keep_alive=keep_alive)
    try:
        session = _BoundedSession()
        for _ in range(2):  # la connexion revient au pool et resert
            response = session.post(url, json={}, timeout=5.0)
            assert response.status_code == 200
            assert response.json()["choices"][0]["message"]["content"] == "ok"
    finally:
        server.shutdown()


def test_the_groq_client_gives_up_a_dripping_model_and_moves_on():
    from agents.client import GroqClient

    server, url = _server(drip_s=0.2)
    try:
        class LocalGroq(GroqClient):
            URL = url

        client = TurnDeadlineClient(LocalGroq(api_key="cle-factice", models=["m1"], timeout=1.0), seconds=5)
        start = time.monotonic()
        with pytest.raises(LLMProviderError):
            client.complete("s", "u")
        assert time.monotonic() - start < 1.5
    finally:
        server.shutdown()


def test_a_pooled_connection_gets_its_full_timeout_back():
    """Le délai réduit à la fin d'une lecture ne doit pas suivre la connexion réutilisée."""
    calls, peers = [], set()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            calls.append(1)
            peers.add(self.client_address)
            first = len(calls) == 1
            if not first:
                time.sleep(0.5)  # le modèle « réfléchit » avant d'envoyer les en-têtes
            self.send_response(200)
            self.send_header("Content-Length", str(len(BODY)))
            self.end_headers()
            for i in range(len(BODY)):
                self.wfile.write(BODY[i:i + 1])
                self.wfile.flush()
                if first and i % 10 == 0:
                    time.sleep(0.08)  # la 1re lecture finit près de son échéance

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        session = _BoundedSession()
        assert session.post(url, json={}, timeout=1.0).status_code == 200
        assert session.post(url, json={}, timeout=5.0).status_code == 200
        assert len(peers) == 1  # même connexion TCP
    finally:
        server.shutdown()
