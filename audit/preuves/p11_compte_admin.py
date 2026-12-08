"""SEC-06 — Compte administrateur : aucun contrôle de robustesse du mot de passe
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

from _bootstrap import setup, verdict

tmp = tempfile.mkdtemp()
setup(DATABASE_URL=f"sqlite:///{tmp}/preuve.sqlite3", DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD="1")

from django.contrib.auth import get_user_model  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.test import Client  # noqa: E402

call_command("migrate", verbosity=0)
call_command("ensure_admin")
verdict(get_user_model().objects.filter(username="admin", is_superuser=True).exists(),
        "superutilisateur créé avec le mot de passe « 1 » (aucun validateur)")

c = Client()
start = time.time()
codes = [c.post("/admin/login/", {"username": "admin", "password": f"essai{i}"}).status_code for i in range(30)]
c.post("/admin/login/", {"username": "admin", "password": "1"})
ok = c.get("/admin/")
print(f"   30 mots de passe faux en {time.time() - start:.1f} s : codes {sorted(set(codes))}, aucun blocage")
verdict(ok.status_code == 200 and "suivi des coûts" in ok.content.decode(),
        "la 31e tentative (bonne) ouvre l'admin : aucun verrouillage ni ralentissement")
