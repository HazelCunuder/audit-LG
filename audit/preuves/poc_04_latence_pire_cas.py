"""PoC FON-03 : temps d'attente maximal d'UN appel d'agent quand les fournisseurs saturent.

On simule des API qui répondent toujours 429 avec retry-after: 60 et des
timeouts réseau de 15 s (valeur par défaut). Aucune vraie requête n'est faite :
le temps est compté, pas attendu.
"""
import _setup  # noqa: F401

import requests

from agents.client import FallbackClient, GroqClient, LLMProviderError, OpenRouterClient

clock = {"t": 0.0, "http": 0}


class Saturated:
    def __init__(self, mode):
        self.mode = mode

    def post(self, *a, timeout, **k):
        clock["http"] += 1
        if self.mode == "timeout" or (self.mode == "mixte" and clock["http"] % 3 != 1):
            clock["t"] += timeout
            raise requests.Timeout()
        class R:
            status_code = 429
            headers = {"retry-after": "60"}
        return R()


def sleep(s):
    clock["t"] += s


for mode in ("429", "mixte"):
    clock.update(t=0.0, http=0)
    groq = GroqClient(api_key="x", session=Saturated(mode), sleep=sleep)
    orr = OpenRouterClient(models=["google/gemma-4-31b-it:free", "google/gemma-4-26b-a4b-it:free", "openrouter/free"],
                           api_key="x", session=Saturated(mode), sleep=sleep)
    try:
        FallbackClient([groq, orr]).complete("s", "u")
    except LLMProviderError:
        pass
    print(f"[{mode}] un appel d'agent : {clock['http']} requêtes HTTP, {clock['t']:.0f} s simulées")

print("Vote : request_with_retry(attempts=2) x 5 IA -> jusqu'à", 2 * 5, "appels de ce type d'affilée")
