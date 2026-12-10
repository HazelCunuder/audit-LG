# Lancer depuis la racine du dépôt, serveur démarré à part (voir audit/preuves/README.md) :
#   FAKE_AI=1 DJANGO_DEBUG=1 daphne -p 8765 config.asgi:application
#   python audit/preuves/scripts/qual08_selecteur_role.py
"""QUAL-08 — Les libellés du sélecteur de rôle débordent de leur bouton entre
1024 et 1150 px de large (la page passe en 2 colonnes, le sélecteur garde 4
boutons par ligne). Capture dans audit/preuves/contre_audit/sorties/qual08_selecteur_1024_apres.png."""
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8765/"

with sync_playwright() as p:
    nav = p.chromium.launch(executable_path="/home/hazel/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome")  # Chrome installé sur la machine
    for largeur in (1024, 1100, 1280):
        page = nav.new_page(viewport={"width": largeur, "height": 800})
        page.goto(URL)
        libelles = page.query_selector_all("fieldset label")
        deborde = sum(l.evaluate("e => e.scrollWidth > e.clientWidth") for l in libelles)
        print(f"[QUAL-08] largeur {largeur} px : libellés de rôle qui débordent = {deborde}/{len(libelles)}")
        if largeur == 1024:
            page.locator("fieldset").screenshot(path="audit/preuves/contre_audit/sorties/qual08_selecteur_1024_apres.png")
    nav.close()
