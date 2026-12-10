import os, random, sys
sys.path.insert(0, "/tmp/loupgarou_94ab311")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_SECRET_KEY="x", FAKE_AI="1")
import django; django.setup()
from collections import Counter
from engine.engine import GameEngine
from engine.models import Role
from game.providers import FakeAIProvider

first_speaker, first_voter, debate_calls = Counter(), Counter(), []
witch_ctx = []
for seed in range(200):
    eng = GameEngine(rng=random.Random(seed)); st = eng.start("Humain", Role.VILLAGEOIS)
    fake = FakeAIProvider(rng=random.Random(seed), delay_s=0)
    log = []
    class P:
        def get_action(self, pid, ctx):
            log.append((st.cycle, ctx["phase"], pid))
            if st.get(pid).role == Role.SORCIERE and ctx["phase"] == "jour_debat":
                witch_ctx.append((st.cycle, ctx["my_night_actions"], len(ctx["main_room_log"])))
            if st.get(pid).is_human:
                if "day_vote" in ctx["legal_action_types"]:
                    o = [p["id"] for p in ctx["alive_players"] if p["id"] != pid]
                    return {"message": None, "action": {"type": "day_vote", "target": o[0]}}
                return {"message": "Bonjour", "action": None}
            return fake.get_action(pid, ctx)
    eng.play(P())
    for c in sorted({c for c, _, _ in log}):
        deb = [pid for cc, ph, pid in log if cc == c and ph == "jour_debat"]
        vot = [pid for cc, ph, pid in log if cc == c and ph == "jour_vote"]
        if deb:
            first_speaker[(c, deb[0] == "human")] += 1
            alive = len(set(deb))
            debate_calls.append((len([d for d in deb if d != "human"]) / max(1, alive - 1), seed, c, deb))
        if vot:
            first_voter[(c, vot[0] == "human")] += 1
print("[FON-07] (jour, l'humain ouvre le débat ?) :", dict(sorted(first_speaker.items())))
print("[FON-07] (jour, l'humain vote le premier ?) :", dict(sorted(first_voter.items())))
m = max(debate_calls); print("[COUT-01] max", m[:3], m[3]); print(Counter(Counter(x[3]).most_common(1)[0][1] for x in debate_calls))
w = [x for x in witch_ctx if x[1]]
print("[FON-08] contextes de jour de la sorcière IA avec my_night_actions non vide :", len(w), "exemple :", w[:1])
print("[COUT-01] max de tours de débat d'une IA dans une journée :", max(max(Counter(d for d in x[3] if d != "human").values()) for x in debate_calls))
