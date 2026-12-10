import os, sys, json
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test", OPENROUTER_MODELS="openrouter/free,openrouter/auto,google/gemma-4-31b-it:free")
import django; django.setup()
from agents.client import OpenRouterClient, GroqClient
sent = []
class R:
    status_code = 200
    def json(self): return {"choices": [{"message": {"content": '{"message": null, "action": null}'}, "finish_reason": "stop"}], "usage": {"total_tokens": 1}}
class S:
    def post(self, url, json=None, headers=None, timeout=None):
        sent.append((url, json, sorted(headers))); return R()
c = OpenRouterClient(api_key="k", session=S()); g = GroqClient(api_key="k", session=S())
print("[RGPD-03] modèles OpenRouter retenus :", c.models)
c.complete("sys", "Joueurs vivants : human (Camille Martin)")
g.complete("sys", "x")
for url, body, hdrs in sent:
    print("  ", url.split('/')[2], "| model:", body["model"], "| provider:", body.get("provider"), "| response_format:", body.get("response_format"), "| en-têtes:", hdrs)
