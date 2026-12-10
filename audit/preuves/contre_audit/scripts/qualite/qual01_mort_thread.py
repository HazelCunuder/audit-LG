"""Contre-audit QUAL-01 / QUAL-11 : mort du thread de jeu provoquée par un faux
fournisseur d'IA qui lève une exception. Lancer depuis la racine du dépôt :
  DJANGO_SETTINGS_MODULE=config.settings_test FAKE_AI=1 python <ce script>
"""
import io
import logging
import os
import sys
import threading
import time

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
os.environ["FAKE_AI"] = "1"

# Même configuration que daphne en production (cli.py : basicConfig, verbosity 1 = INFO).
buf = io.StringIO()
logging.basicConfig(level=logging.INFO, stream=buf, format="%(asctime)-15s %(levelname)-8s %(message)s")

import django  # noqa: E402

django.setup()
from django.test import Client, override_settings  # noqa: E402

import game.session as gs  # noqa: E402


class Boom:
    def get_action(self, player_id, context):
        raise RuntimeError("panne injectée dans le fournisseur")


with override_settings(PHASE_PAUSE_S=0.01, ALLOWED_HOSTS=["*"]):
    real = gs.build_ai_provider
    gs.build_ai_provider = lambda *a, **k: Boom()
    try:
        s = gs.session
        from engine.models import Role
        s.start("cle-proprio", "PseudoSecret", Role.VILLAGEOIS)
        gid = s.game_id
        deadline = time.time() + 10
        while s.running and time.time() < deadline:
            time.sleep(0.05)
        print("running après panne :", s.running, "| phase :", s.engine.state.phase if s.engine else None)
        print("interrupted :", s.interrupted)
        log_room = [m["text"] for m in s.engine.state.main_room_log] if s.engine else []
        print("annonce d'interruption dans le fil :", gs.INTERRUPTED_TEXT in log_room)
        print("thread game-loop vivant :", any(t.name == "game-loop" and t.is_alive() for t in threading.enumerate()))
        snap = s.snapshot()
        print("snapshot['interrupted'] :", snap.get("interrupted"))
        r = Client().get("/healthz/")
        print("/healthz/ :", r.status_code, r.content.decode())
    finally:
        gs.build_ai_provider = real

out = buf.getvalue()
print("---- journal capturé ----")
print(out[:1500])
print("ERROR présent :", " ERROR " in out, "| traceback présent :", "Traceback" in out,
      "| pseudo dans le journal :", "PseudoSecret" in out, "| game_id dans le journal :", gid in out)
