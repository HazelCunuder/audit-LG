"""Contre-audit SEC-05 : un compte admin créé AVANT la correction (mot de passe « 1 »)
reste en place ; ensure_admin ne le revérifie pas et le build passe."""
import sys, tempfile, logging
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
tmp = tempfile.mkdtemp()
setup(DATABASE_URL=f"sqlite:///{tmp}/v.sqlite3", DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD="1")
logging.disable(logging.CRITICAL)
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
call_command("migrate", verbosity=0)
get_user_model().objects.create_superuser("admin", "", "1")  # état de la base avant le correctif
call_command("ensure_admin")  # build Render avec DJANGO_SUPERUSER_PASSWORD=1 : pas d'erreur
c = Client()
c.post(f"/{settings.ADMIN_URL}login/", {"username": "admin", "password": "1"})
print("admin ouvert avec le mot de passe « 1 » après un build réussi :", c.get(f"/{settings.ADMIN_URL}").status_code == 200)
