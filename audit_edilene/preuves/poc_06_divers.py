"""PoC FON-02, FON-05, SEC-03, SEC-05 : vérifications ponctuelles."""
import _setup  # noqa: F401
import io
import os
import random
from collections import defaultdict

from agents.schema import parse_response
from engine.roster import new_game

# FON-02 : aucune limite de longueur sur le message d'un agent (l'humain est limité à 500).
big = parse_response('{"message": "%s", "action": null}' % ("bla " * 5000))
print(f"[FON-02] message d'agent de {len(big['message'])} caractères accepté par parse_response")

# FON-05 : la personnalité est liée au prénom, pas tirée indépendamment.
pairs = defaultdict(set)
for seed in range(200):
    for p in new_game("x", rng=random.Random(seed)).players.values():
        if not p.is_human:
            pairs[p.pseudo].add(p.personality)
print("[FON-05] personnalités observées par prénom sur 200 parties :", dict(pairs))

# SEC-03 : clé secrète de repli en production (DEBUG=0, pas de DJANGO_SECRET_KEY).
import subprocess, sys
env = {k: v for k, v in os.environ.items() if k not in ("DJANGO_SECRET_KEY", "DJANGO_DEBUG")}
out = subprocess.run([sys.executable, "-c", "import _setup; from django.conf import settings; print(settings.DEBUG, settings.SECRET_KEY)"],
                     env=env, capture_output=True, text=True, cwd=os.path.dirname(__file__)).stdout.strip()
print("[SEC-03] DEBUG, SECRET_KEY sans variable d'environnement :", out)

# SEC-05 : ensure_admin accepte un mot de passe d'un caractère.
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test.utils import setup_test_environment, get_runner
from django.conf import settings
from django.db import connection
setup_test_environment()
old = connection.creation.create_test_db(verbosity=0)
os.environ.update(DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD="a")
call_command("ensure_admin", stdout=io.StringIO())
u = get_user_model().objects.get(username="admin")
print(f"[SEC-05] superutilisateur « admin » créé avec le mot de passe « a » : {u.check_password('a')}")
print("[SEC-05] AUTH_PASSWORD_VALIDATORS =", getattr(settings, "AUTH_PASSWORD_VALIDATORS", None))
connection.creation.destroy_test_db(old, verbosity=0)
