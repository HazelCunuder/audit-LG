import os, sys
sys.path[:0] = [".", "audit/preuves/contre_audit/scripts/rgpd_interface/urls500"]
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test")
import django; django.setup()
from django.test import Client, override_settings
with override_settings(ROOT_URLCONF="verif_urls500", DEBUG=False):
    c = Client(raise_request_exception=False)
    r = c.get("/boom/")
    body = r.content.decode()
    print("[QUAL-17] /boom/ ->", r.status_code, "| gabarit du jeu :", "Erreur du serveur — Les Loups-Garous" in body,
          "| CSP :", "Content-Security-Policy" in r.headers, "| style en ligne :", "style=" in body or "<style" in body)
    r = c.get("/inexistant/")
    print("[QUAL-17] /inexistant/ ->", r.status_code, "| gabarit du jeu :", "Page introuvable" in r.content.decode())
