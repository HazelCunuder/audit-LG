"""PERF-02 — Un seul tour d'agent IA peut bloquer la partie plusieurs minutes.

Chaîne réelle (game/providers.py:305-307, agents/client.py:149-174) : Groq
(3 modèles) puis OpenRouter (3 modèles), délai réseau de 15 s par tentative,
et une attente pouvant aller jusqu'à 60 s par fournisseur en cas de quota par
minute (429). Le débat ne vérifie la fin du temps qu'entre deux tours
(engine/day.py:38) : un tour lent dépasse donc les 180 s prévues.

On simule ici les pannes avec une horloge virtuelle (aucun appel réseau).
"""
import requests

from _bootstrap import setup

setup()

from agents.client import FallbackClient, GroqClient, LLMProviderError, OpenRouterClient  # noqa: E402

clock = {"t": 0.0}


class Resp:
    def __init__(self, status, headers=None):
        self.status_code, self.headers = status, headers or {}


class FailingSession:
    """1er modèle : 429 (retry-after 60 s) ; les autres : délai réseau dépassé."""

    def __init__(self, timeout):
        self.timeout = timeout

    def post(self, url, json, headers, timeout):
        if json["model"].startswith(("qwen", "google/gemma-4-31b")):
            return Resp(429, {"retry-after": "60"})
        clock["t"] += timeout
        raise requests.Timeout("simulé")


def fake_sleep(s):
    clock["t"] += s


def build():
    kw = dict(api_key="k", sleep=fake_sleep)
    groq = GroqClient(session=FailingSession(15), **kw)
    orr = OpenRouterClient(models=["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free", "openrouter/free"],
                           session=FailingSession(15), **kw)
    return FallbackClient([groq, orr])


try:
    build().complete("system", "user")
except LLMProviderError:
    pass
print(f"Durée d'UN tour d'agent en panne totale (horloge simulée) : {clock['t']:.0f} s")
print("   = (2 modèles x 15 s + attente 60 s + 2 x 15 s) x 2 fournisseurs")
print(f"   soit {clock['t'] / 180:.1f} fois la durée totale d'un débat (180 s)")

# Le vote n'est pas borné en temps : chaque IA a droit à 2 tentatives (engine/day.py:79).
vote = 5 * 2 * clock["t"]
print(f"Phase de vote, 5 IA en panne : 5 x 2 tentatives x {clock['t']:.0f} s = {vote:.0f} s ({vote / 60:.0f} min) de blocage")
