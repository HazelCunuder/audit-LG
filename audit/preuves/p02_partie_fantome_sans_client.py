"""SEC-02 — Une partie lancée sans jamais ouvrir de WebSocket n'est jamais
abandonnée : elle bloque le serveur pour tous et consomme des appels IA.

Le minuteur d'abandon (IDLE_ABANDON_S) n'est armé que dans
GameSession.client_disconnected() (game/session.py:127-139) : si aucun client
ne s'est jamais connecté, il n'y a jamais de déconnexion, donc jamais d'abandon.
Un simple script (GET / pour le jeton CSRF, puis POST /nouvelle-partie/) suffit.

Les délais sont réduits (abandon 0,5 s, humain 1 s, débat 3 s) pour que la démonstration dure
quelques secondes ; en production (75 s / 180 s) la partie fantôme dure
plusieurs dizaines de minutes et peut être relancée en boucle.
"""
import time

from _bootstrap import setup, verdict

setup(IDLE_ABANDON_S=0.5, HUMAN_TIMEOUT_S=1, DEBATE_DURATION_S=3, FAKE_AI_DELAY_S=0.02)

from django.test import Client  # noqa: E402

import game.providers as providers  # noqa: E402
from game.session import session  # noqa: E402

calls = {"n": 0}
original = providers.FakeAIProvider.get_action


def counting(self, player_id, context):
    calls["n"] += 1
    return original(self, player_id, context)


providers.FakeAIProvider.get_action = counting

attacker = Client(enforce_csrf_checks=True)
csrf = attacker.get("/").cookies["csrftoken"].value
resp = attacker.post("/nouvelle-partie/", {"pseudo": "bot", "csrfmiddlewaretoken": csrf})
print("POST /nouvelle-partie/ ->", resp.status_code, resp["Location"], "(aucun WebSocket ouvert ensuite)")

time.sleep(1.5)  # 3 x IDLE_ABANDON_S
still_running = session.running
print(f"   clients connectés={session.clients}, minuteur d'abandon armé={session._idle_timer is not None}")
busy = "Partie déjà en cours" in Client().get("/").content.decode()
verdict(still_running, f"partie toujours en cours après 3 x IDLE_ABANDON_S (running={still_running})")
verdict(busy, "un autre visiteur est bloqué (« Partie déjà en cours »)")
print(f"   appels d'agents IA effectués pendant ce temps sans aucun humain : {calls['n']}")

deadline = time.time() + 60
while session.running and time.time() < deadline:
    time.sleep(0.2)
print(f"   la partie fantôme s'est jouée jusqu'au bout : phase={session.engine.state.phase.value}, "
      f"appels IA={calls['n']}")
