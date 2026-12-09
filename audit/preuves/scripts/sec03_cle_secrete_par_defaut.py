"""SEC-03 — Sans DJANGO_SECRET_KEY, la production démarre en silence avec une
clé secrète publique (écrite dans config/settings.py:16-18), et le contrôle
officiel `manage.py check --deploy` ne la signale pas.
"""
import os
import subprocess
import sys

from _commun import ROOT, verdict

env = {k: v for k, v in os.environ.items() if k != "DJANGO_SECRET_KEY"}
env.update(DJANGO_SETTINGS_MODULE="config.settings", DJANGO_DEBUG="0")
code = "import django; django.setup(); from django.conf import settings; print(settings.DEBUG, settings.SECRET_KEY)"
out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True).stdout.strip()
print("DEBUG / SECRET_KEY en production sans variable :", out)
verdict(out.endswith("change-me-" + "x" * 40), "la clé utilisée est celle, publique, du dépôt")

check = subprocess.run([sys.executable, "manage.py", "check", "--deploy"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
# Après correction, le démarrage échoue (ImproperlyConfigured) : le défaut ne passe plus inaperçu.
flagged = "W009" in check.stdout + check.stderr or "ImproperlyConfigured" in check.stderr
verdict(not flagged, "`check --deploy` ne lève pas l'alerte security.W009 (clé faible) : le défaut passe inaperçu")

from django.core import signing  # noqa: E402
from django.conf import settings as dj  # noqa: E402

dj.configure(SECRET_KEY="change-me-" + "x" * 40)
forged = signing.dumps({"player_key": "valeur-choisie-par-l-attaquant"}, salt="django.contrib.sessions.backends.signed_cookies", compress=True)
print("Exemple de cookie de session forgé avec la clé publique :", forged[:60] + "…")
