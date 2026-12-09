"""SEC-05 — Compte administrateur : aucun contrôle de robustesse du mot de passe
et aucune limitation des tentatives de connexion sur /admin/.

- config/settings.py ne définit pas AUTH_PASSWORD_VALIDATORS ;
- ensure_admin (monitoring/management/commands/ensure_admin.py:28) crée le
  superutilisateur sans valider le mot de passe ;
- /admin/ est à l'adresse par défaut, sans limitation de débit ni 2FA.
Base SQLite jetable dans un dossier temporaire.
"""
import os
import tempfile
import time

from _commun import setup, verdict

tmp = tempfile.mkdtemp()
setup(DATABASE_URL=f"sqlite:///{tmp}/preuve.sqlite3", DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD="1")

from django.contrib.auth import get_user_model  # noqa: E402
from django.conf import settings  # noqa: E402
from django.core.management import CommandError, call_command  # noqa: E402
from django.test import Client  # noqa: E402

call_command("migrate", verbosity=0)
try:
    call_command("ensure_admin")
except CommandError as exc:
    print(f"   ensure_admin a échoué : {exc}")
verdict(get_user_model().objects.filter(username="admin", is_superuser=True).exists(),
        "superutilisateur créé avec le mot de passe « 1 » (aucun validateur)")

# Suite du scénario avec un compte existant (créé ici sans validation), pour tester le blocage.
password = "1"
if not get_user_model().objects.filter(username="admin").exists():
    get_user_model().objects.create_superuser("admin", "", password)

login = f"/{settings.ADMIN_URL}login/"
c = Client()
start = time.time()
codes = [c.post(login, {"username": "admin", "password": f"essai{i}"}).status_code for i in range(30)]
c.post(login, {"username": "admin", "password": password})
ok = c.get(f"/{settings.ADMIN_URL}")
print(f"   30 mots de passe faux en {time.time() - start:.1f} s : codes {sorted(set(codes))}")
verdict(ok.status_code == 200 and "suivi des coûts" in ok.content.decode(),
        "la 31e tentative (bonne) ouvre l'admin : aucun verrouillage ni ralentissement")
