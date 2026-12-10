# Lancer depuis la racine du dépôt, serveur démarré à part (voir audit/preuves/README.md) :
#   FAKE_AI=1 FAKE_AI_DELAY_S=0.3 DJANGO_DEBUG=1 daphne -p 8765 config.asgi:application
#   python audit/preuves/scripts/qual26_fil_incremental.py [chemin de Chromium]
"""QUAL-26 — Les fils de discussion (zones aria-live) étaient vidés puis
reconstruits à chaque message : un lecteur d'écran pouvait relire tout le fil.
Le script observe #main-log pendant une partie (IA scriptée) et compte les
nœuds retirés et ajoutés. Attendu après correction : 0 nœud retiré, un nœud
ajouté par message."""
import sys

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8765"

with sync_playwright() as p:
    options = {"executable_path": sys.argv[1]} if len(sys.argv) > 1 else {"channel": "chrome"}
    nav = p.chromium.launch(**options)
    page = nav.new_page(viewport={"width": 1280, "height": 800})
    page.goto(URL + "/")
    page.fill("input[name=pseudo]", "Lecteur")
    page.click("fieldset label:has(input[value=villageois])")
    page.click("button[type=submit]")
    page.wait_for_url("**/jouer/")
    page.wait_for_selector("#main-log p")
    page.evaluate("""() => {
      window.__mutations = {added: 0, removed: 0};
      new MutationObserver((records) => records.forEach((r) => {
        window.__mutations.added += r.addedNodes.length;
        window.__mutations.removed += r.removedNodes.length;
      })).observe(document.getElementById('main-log'), {childList: true});
      window.__start = document.querySelectorAll('#main-log > p').length;
    }""")
    # wait_for_function évalue une chaîne, ce que la CSP du site interdit : on sonde.
    for _ in range(600):
        if page.evaluate("() => document.querySelectorAll('#main-log > p').length - window.__start") >= 3:
            break
        page.wait_for_timeout(100)
    m = page.evaluate("() => window.__mutations")
    messages = page.evaluate("() => document.querySelectorAll('#main-log > p').length - window.__start")
    print(f"[QUAL-26] nouveaux messages : {messages} · nœuds ajoutés : {m['added']} · nœuds retirés : {m['removed']}")
    print("[QUAL-26]", "[non reproduit] seuls les nouveaux messages sont ajoutés" if m["removed"] == 0
          else "[reproduit] le fil est reconstruit à chaque message")
    nav.close()
