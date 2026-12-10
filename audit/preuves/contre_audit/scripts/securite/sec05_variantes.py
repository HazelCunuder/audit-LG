"""Contre-audit SEC-05 : contournement du blocage par variantes du nom d'utilisateur,
blocage du compte légitime (déni de service), ensure_admin."""
import sys, tempfile, logging
sys.path.insert(0, "audit/preuves/scripts")
from _commun import setup
tmp = tempfile.mkdtemp()
pw = "Corr3ct-Horse-Battery-77"
setup(DATABASE_URL=f"sqlite:///{tmp}/v.sqlite3", DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD=pw)
logging.disable(logging.CRITICAL)
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
call_command("migrate", verbosity=0)
call_command("ensure_admin")
print("ensure_admin avec mot de passe fort : superuser créé =", get_user_model().objects.filter(username="admin", is_superuser=True).exists())
login = f"/{settings.ADMIN_URL}login/"
def try_login(u, p, xff=None):
    c = Client(HTTP_X_FORWARDED_FOR=xff) if xff else Client()
    r = c.post(login, {"username": u, "password": p})
    ok = c.get(f"/{settings.ADMIN_URL}").status_code == 200
    return r.status_code, ok
print("1) 5 échecs sur 'admin' :", [try_login("admin", f"x{i}")[0] for i in range(5)])
print("   bon mot de passe ensuite (légitime) :", try_login("admin", pw), "-> (code, admin ouvert)")
for variant in ("ａｄｍｉｎ", "admin ", " admin", "Admin", "ad­min"):
    print(f"   variante {variant!r} + bon mot de passe :", try_login(variant, pw))
