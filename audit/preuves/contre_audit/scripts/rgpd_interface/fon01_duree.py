"""FON-01 (canal résiduel) : la DURÉE de « Nuit — la sorcière » vue par un loup humain
dépend des potions restantes de la sorcière IA (0, 1 ou 2 appels)."""
import os, sys, threading, time
sys.path.insert(0, ".")
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test", FAKE_AI="1", FAKE_AI_DELAY_S="0.5",
                  PHASE_PAUSE_S="0.3", DEBATE_DURATION_S="2", HUMAN_TIMEOUT_S="5", IDLE_ABANDON_S="600")
import django; django.setup()
from engine.models import Role
from game.session import session

results = []
for attempt in range(12):
    session.start(f"k{attempt}", "LoupHumain", Role.LOUP)
    seen, t0 = [], time.monotonic()
    while session.running and time.monotonic() - t0 < 60:
        snap = session.snapshot()
        if snap.get("active"):
            seen.append((time.monotonic(), snap["cycle"], snap["phase"], snap["players"]))
            p = snap["pending"]
            if p:
                tgt = p["targets"][0]["id"] if p["targets"] else None
                session.human.submit(p["id"], {"target": tgt, "accept": True, "message": "ok" if p["kind"] == "debate" else ""})
        time.sleep(0.02)
    eng = session.engine
    # durée d'affichage de la phase sorcière, par nuit, avant l'arrivée du jour
    for cyc in sorted({c for _, c, _, _ in seen}):
        ts = [t for t, c, ph, _ in seen if c == cyc and ph == "nuit_sorciere"]
        if ts:
            results.append((cyc, round(ts[-1] - ts[0], 1)))
    session.abandon()
print("(nuit, durée affichée de « Nuit — la sorcière » en s, pause d'aube de 0,3 s comprise) :")
from collections import Counter
print(sorted(Counter(results).items()))
