"""PERF-01 — Un seul tour d'agent IA peut-il bloquer la partie plusieurs minutes ?

Avant correction : chaque modèle avait 15 s de délai réseau, une attente
pouvait aller jusqu'à 60 s par fournisseur en cas de quota par minute (429),
avec un deuxième passage, puis le fournisseur de secours : 210 s pour un tour,
et 5 × 2 × 210 s = 35 min pour une phase de vote où les IA sont en panne.

Ce script reproduit la chaîne de production (game/providers.py,
build_ai_provider) : disjoncteur (MonitoredClient) → échéance du tour
(TurnDeadlineClient) → Groq (3 modèles) puis OpenRouter (2 modèles). Les pannes
sont simulées avec une horloge virtuelle : aucun appel réseau, aucune attente.
"""
from contextlib import suppress

import requests

from _commun import setup

setup()

from agents.client import (  # noqa: E402
    FallbackClient,
    GroqClient,
    LLMProviderError,
    OpenRouterClient,
    TurnDeadlineClient,
)
from game.providers import AIHealth, MonitoredClient  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


clock = Clock()


class Resp:
    def __init__(self, status, headers=None):
        self.status_code, self.headers = status, headers or {}


class FailingSession:
    """1er modèle de chaque fournisseur : 429 (retry-after 60 s) ; les autres : délai réseau dépassé."""

    def post(self, url, json, headers, timeout):
        if json["model"].startswith(("qwen", "google/gemma-4-31b")):
            return Resp(429, {"retry-after": "60"})
        clock.now += timeout
        raise requests.Timeout("simulé")


def build_chain():
    kw = dict(api_key="k", session=FailingSession(), sleep=clock.sleep, clock=clock)
    groq = GroqClient(**kw)
    openrouter = OpenRouterClient(models=["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free"], **kw)
    return TurnDeadlineClient(FallbackClient([groq, openrouter], clock=clock), clock=clock)


# 1. Un tour d'IA, fournisseurs en panne totale.
with suppress(LLMProviderError):
    build_chain().complete("system", "user")
turn = clock.now
print(f"Durée d'UN tour d'agent en panne totale (horloge simulée) : {turn:.0f} s (avant correction : 210 s)")

# 2. Une phase de vote : 5 IA, 2 tentatives chacune (engine/day.py, request_with_retry).
clock.now = 0.0
health = AIHealth()
monitored = MonitoredClient(build_chain(), health, clock=clock)
calls = 0
for _ in range(5 * 2):
    with suppress(LLMProviderError):
        monitored.complete("system", "user")
    calls += 1
print(f"Phase de vote, 5 IA en panne : {clock.now:.0f} s pour {calls} tentatives "
      f"(avant correction : 2100 s, soit 35 min)")
print(f"   bandeau « IA injoignables » affiché : {health.down} ; "
      f"disjoncteur ouvert pendant {AIHealth.COOLDOWN_S:.0f} s après 2 échecs consécutifs")
