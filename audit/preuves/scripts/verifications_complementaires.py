# Lancer depuis la racine du dépôt : python audit/preuves/scripts/verifications_complementaires.py  (SEC-02, RGPD-04, FON-06, FON-03, COUT-05, PERF-01)
import os, sys, time, random, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _commun import setup  # réglages de test, clé jetable (obligatoire depuis SEC-03)
setup(FAKE_AI_DELAY_S="0.01", PHASE_PAUSE_S="0.01", IDLE_ABANDON_S="0.5", DEBATE_DURATION_S="2", HUMAN_TIMEOUT_S="1")
from django.test import Client
from game.session import session

# 1. Partie lancée par une simple requête POST, sans jamais ouvrir de WebSocket
c = Client()
r = c.post("/nouvelle-partie/", {"pseudo": "bot", "role": "aleatoire"})
time.sleep(2.5)  # 5 fois le délai d'abandon
busy = "Partie déjà en cours" in Client().get("/").content.decode()
print(f"[SEC-02] après 5×IDLE_ABANDON_S sans WebSocket : partie en cours={session.running}, autre visiteur bloqué={busy}, minuteur armé={session._idle_timer is not None}")

# 2. Après abandon, l'ancien propriétaire reste propriétaire (RGPD-04)
session.abandon(); time.sleep(0.2)
print(f"[RGPD-04] après abandon : owner conservé={session.owner is not None}, is_owner(ancien)={session.is_owner(session.owner)}")

# 3. Personnalité toujours liée au même prénom (FON-06)
from engine.roster import new_game
seen = {}
for s in range(300):
    for p in new_game("x", rng=random.Random(s)).players.values():
        if not p.is_human: seen.setdefault(p.pseudo, set()).add(p.personality)
print("[FON-06] personnalités observées par prénom sur 300 parties :", {k: sorted(v) for k, v in seen.items()})

# 4. Vote : relance si réponse invalide ? (FON-03)
from engine.day import collect_votes
from engine.models import Phase
class P:
    n = 0
    def get_action(self, pid, ctx): P.n += 1; return {"message": None, "action": {"type": "day_vote", "target": "Sarah"}}
st = new_game("x", rng=random.Random(0)); st.phase = Phase.JOUR_VOTE
collect_votes(st, P(), rng=random.Random(0))
per_voter = P.n / len(st.alive_ids())
print(f"[FON-03] réponse présente mais cible invalide : {per_voter:.0f} appel(s) par votant, "
      + ("pas de relance" if per_voter == 1 else "relance avec la raison du refus"))

# 5. Client OpenRouter appelé sans clé (COUT-05)
import requests as _requests
from game.providers import build_ai_provider
sent = []
_real_post = _requests.Session.post
def _counting_post(self, url, **kw):
    sent.append((url, kw.get("headers", {}).get("Authorization")))
    raise _requests.ConnectionError("aucun réseau dans la preuve")
_requests.Session.post = _counting_post
saved = {k: os.environ.pop(k, None) for k in ("OPENROUTER_API_KEY", "GROQ_API_KEY")}
os.environ["GROQ_API_KEY"] = "cle-groq-factice"  # Groq configuré, OpenRouter non : cas courant en local
try:
    ai = build_ai_provider(new_game("x", rng=random.Random(0)), fake=False)
    ai.get_action("ia_1", {"phase": "jour_debat", "alive_players": [], "main_room_log": [], "self_role": "villageois"})
finally:
    _requests.Session.post = _real_post
    os.environ.pop("GROQ_API_KEY", None)
    os.environ.update({k: v for k, v in saved.items() if v is not None})
sans_cle = sum(1 for _, auth in sent if auth in ("Bearer None", "Bearer "))
print(f"[COUT-05] Groq en échec, OpenRouter sans clé : {sans_cle} requête(s) envoyée(s) avec « Bearer None » "
      f"(sur {len(sent)} requêtes HTTP)")

# 6. Latence pire cas d'un tour d'IA, avec la chaîne de production (échéance du tour, PERF-01)
import requests
from agents.client import GroqClient, FallbackClient, OpenRouterClient, TurnDeadlineClient
clock = [0.0]
def now():
    return clock[0]
class R:
    def __init__(s, code, h=None): s.status_code, s.headers = code, h or {}
    def json(s): return {}
class Sess:
    def post(s, url, json, headers, timeout):
        if json["model"].endswith("a"):              # 1er modèle : 429 immédiat, retry-after 60
            return R(429, {"retry-after": "60"})
        clock[0] += timeout; raise requests.Timeout() # autres modèles : délai réseau dépassé
sleep = lambda s: clock.__setitem__(0, clock[0] + s)
def chain(session_cls):
    mk = lambda cls: cls(models=["xa", "xb", "xc"], api_key="k", session=session_cls(), sleep=sleep, clock=now)
    return TurnDeadlineClient(FallbackClient([mk(GroqClient), mk(OpenRouterClient)], clock=now), clock=now)
try: chain(Sess).complete("s", "u")
except Exception: pass
print(f"[PERF-01] pire cas d'UN tour d'IA (3 modèles par fournisseur, 429 puis délais) : {clock[0]:.0f} s")
clock[0] = 0.0
class Sess2(Sess):
    def post(s, url, json, headers, timeout):
        clock[0] += timeout; raise requests.Timeout()
try: chain(Sess2).complete("s", "u")
except Exception: pass
print(f"[PERF-01] si tous les modèles dépassent le délai : {clock[0]:.0f} s")

# 7. Contraste du bandeau « tous les autres joueurs sont des IA » (QUAL-07), formule WCAG 2
import re
css = open("game/styles/source.css", encoding="utf-8").read()
couleur = re.search(r"--color-blood-light:\s*#([0-9a-fA-F]{6})", css).group(1)
def luminance(hexa):
    c = [int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
print(f"[QUAL-07] contraste #{couleur} sur fond noir : {(luminance(couleur) + 0.05) / 0.05:.2f}:1 (seuil WCAG AA : 4.5:1)")
