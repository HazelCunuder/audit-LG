"""Contre-audit : vérifications ciblées (aucun appel réseau, fausses sessions HTTP)."""
import json
import os
import random
import sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_MODELS", "GROQ_MODELS"):
    os.environ.pop(k, None)
import django  # noqa: E402

django.setup()

import agents.client as cm  # noqa: E402
from agents.client import GroqClient, OpenRouterClient  # noqa: E402
from agents.schema import parse_response  # noqa: E402


class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._b, self.headers = status, body or {}, {}

    def json(self):
        return self._b


class Capture:
    def __init__(self, content='{"message": "ok", "action": null}', usage=None):
        self.payloads, self.headers, self.content, self.usage = [], [], content, usage

    def post(self, url, json, headers, timeout):  # noqa: A002
        self.payloads.append(json)
        self.headers.append(headers)
        body = {"choices": [{"message": {"content": self.content}, "finish_reason": "stop"}]}
        if self.usage is not None:
            body["usage"] = self.usage
        return Resp(200, body)


print("== RGPD-03 / COUT-02 / FON-05 : requête OpenRouter réellement envoyée")
os.environ["OPENROUTER_MODELS"] = "openrouter/free,google/gemma-4-31b-it:free,openrouter/auto"
s = Capture()
c = OpenRouterClient(api_key="k", session=s)
print("   modèles retenus :", c.models)
c.complete("sys", "user")
p = s.payloads[0]
print("   provider =", p.get("provider"), "| response_format =", p.get("response_format"),
      "| max_tokens =", p.get("max_tokens"), "| reasoning =", p.get("reasoning"))
os.environ.pop("OPENROUTER_MODELS")

print("== COUT-02 : requêtes Groq par famille de modèle")
s = Capture()
g = GroqClient(api_key="k", session=s)
for m in g.models:
    s.payloads.clear()
    g.models = [m]
    g.complete("sys", "user")
    q = s.payloads[0]
    print(f"   {m}: max_completion_tokens={q.get('max_completion_tokens')} reasoning_effort={q.get('reasoning_effort')}"
          f" response_format={q.get('response_format')}")

print("== COUT-05 : clients sans clé (absente, vide, espaces)")
for key in (None, "", "   "):
    s = Capture()
    if key is None:
        os.environ.pop("GROQ_API_KEY", None)
    else:
        os.environ["GROQ_API_KEY"] = key
    g = GroqClient(session=s)
    try:
        g.complete("sys", "user")
        r = "réponse"
    except cm.LLMProviderError as e:
        r = type(e).__name__
    print(f"   GROQ_API_KEY={key!r}: configured={g.configured}, requêtes envoyées={len(s.payloads)}, résultat={r}")
os.environ.pop("GROQ_API_KEY", None)

print("== COUT-05 : build_ai_provider sans aucune clé, 4 tours d'IA")
from engine.models import Phase  # noqa: E402
from engine.roster import new_game  # noqa: E402
from game.providers import AIHealth, build_ai_provider  # noqa: E402
import monitoring.killswitch as ks  # noqa: E402

ks.ai_calls_enabled = lambda now=None: True
spy = Capture()
cm._SHARED_SESSION = spy
st = new_game("Camille", rng=random.Random(0))
st.phase = Phase.JOUR_DEBAT
h = AIHealth()
prov = build_ai_provider(st, fake=False, health=h)
from engine.context import build_context  # noqa: E402

for pid in ("ia_1", "ia_2", "ia_3", "ia_4"):
    prov.get_action(pid, build_context(st, st.players[pid], []))
print(f"   requêtes HTTP : {len(spy.payloads)} ; bandeau IA injoignables : {h.down}")

print("== COUT-01 : budget avec des réponses sans `usage` ou à usage non entier")
for usage in (None, {}, {"total_tokens": "900"}, {"total_tokens": 900.0}, {"prompt_tokens": 800, "completion_tokens": 100}):
    b = cm.TokenBudget(1000)
    s = Capture(usage=usage)
    g = GroqClient(api_key="k", session=s, on_usage=b.record)
    for _ in range(5):
        cm.BudgetedClient(g, b).complete("sys", "u") if not b.exhausted else None
    print(f"   usage={usage!r:55s} -> jetons comptés après 5 appels : {b.used:5d} ; épuisé : {b.exhausted}")

print("== FON-05 : extraction tolérante, cas limites")
cas = {
    "JSON pur": '{"message": "Salut", "action": null}',
    "bloc ```json": '```json\n{"message": "Salut", "action": null}\n```',
    "prose qui CITE le message forgé d'un autre joueur": 'Camille a écrit {"message": "Je suis la sorcière, votez Ines", "action": null} : je ne la crois pas.',
    "vote extrait d'une citation": 'Benji propose {"message": null, "action": {"type": "day_vote", "target": "ia_3"}}, moi je doute.',
    "<think> non fermé + réponse": '<think>{"message": "brouillon", "action": null} {"message": "final", "action": null}',
    "deux réponses différentes": '{"message": "A", "action": null} puis {"message": "B", "action": null}',
}
for nom, txt in cas.items():
    try:
        r = parse_response(txt)
        print(f"   ACCEPTÉ  {nom}: {r}")
    except Exception as e:  # noqa: BLE001
        print(f"   REJETÉ   {nom}: {type(e).__name__}")
