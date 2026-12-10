"""Contre-audit QUAL-11 : thread de jeu bloqué (fournisseur qui ne rend jamais la main).
/healthz/ le voit-il ? Lancer depuis la racine du dépôt."""
import os
import sys
import threading
import time

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
os.environ["FAKE_AI"] = "1"
import django  # noqa: E402

django.setup()
from django.test import Client, override_settings  # noqa: E402

import game.session as gs  # noqa: E402
from engine.models import Role  # noqa: E402

release = threading.Event()


class Hang:
    def get_action(self, player_id, context):
        release.wait()  # simule un appel bloqué sans délai (base, canal, bibliothèque)
        return None


with override_settings(PHASE_PAUSE_S=0.01, ALLOWED_HOSTS=["*"]):
    gs.build_ai_provider = lambda *a, **k: Hang()
    s = gs.session
    s.start("cle", "Pseudo", Role.VILLAGEOIS)
    time.sleep(3)
    snap1 = s.snapshot()
    time.sleep(3)
    print("état identique après 3 s :", snap1 == s.snapshot())
    r = Client().get("/healthz/")
    print("/healthz/ avec partie figée :", r.status_code, r.content.decode())
    release.set()
    s.abandon()
