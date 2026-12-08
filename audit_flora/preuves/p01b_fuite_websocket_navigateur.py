# Lancer depuis la racine du dépôt, serveur démarré à part (voir audit/preuves/README ou le rapport, C1) :
#   FAKE_AI=1 HUMAN_TIMEOUT_S=60 DEBATE_DURATION_S=8 PHASE_PAUSE_S=0.3 DJANGO_DEBUG=1 daphne -p 8765 config.asgi:application
#   python audit/preuves/p01b_fuite_websocket_navigateur.py
"""Preuve C1 dans de vrais navigateurs : deux contextes de navigation séparés
(= deux personnes, deux ordinateurs, cookies distincts). Captures dans audit/preuves/captures/."""
import time
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8765"
OUT = "audit/preuves/captures"

def lancer(page, pseudo, role):
    page.goto(URL + "/")
    page.fill("input[name=pseudo]", pseudo)
    page.check(f"input[name=role][value={role}]", force=True)
    page.click("button[type=submit]")
    page.wait_for_url("**/jouer/")

def jouer_jusqu_a_la_fin(page, limite_s=240):
    """Alice joue normalement : à chaque demande, elle choisit la 1re cible ou passe."""
    fin = time.time() + limite_s
    while time.time() < fin:
        if page.is_visible("#end"):
            return True
        if page.is_visible("#action") and page.is_visible("#buttons button"):
            cibles = page.query_selector_all("#targets button")
            boutons = page.query_selector_all("#buttons button")
            try:
                if cibles:
                    cibles[0].click(); boutons[0].click()
                else:
                    boutons[-1].click()   # « Passer », « Laisser faire »
            except Exception:
                pass
        time.sleep(0.3)
    return False

with sync_playwright() as p:
    nav = p.chromium.launch(channel="chrome")  # Chrome installé sur la machine
    alice = nav.new_context(viewport={"width": 1280, "height": 800}).new_page()
    bob = nav.new_context(viewport={"width": 1280, "height": 800}).new_page()

    # 1. Alice joue une partie complète, puis reste sur l'écran de fin.
    lancer(alice, "Alice", "villageois")
    assert jouer_jusqu_a_la_fin(alice), "la partie d'Alice n'est pas terminée à temps"
    alice.screenshot(path=f"{OUT}/1_alice_fin_de_partie.png")
    print("1. Partie d'Alice terminée, son onglet reste ouvert sur l'écran de fin.")

    # 2. Bob, sur un autre ordinateur, lance sa partie en loup.
    lancer(bob, "Bob", "loup")
    bob.wait_for_selector("#action:not(.hidden)", timeout=30000)   # demande « choisis une victime »
    time.sleep(1)
    bob.screenshot(path=f"{OUT}/2_bob_son_ecran.png")
    print("2. Bob voit sa partie :", bob.inner_text("#role"), "|", bob.inner_text("#wolf-mates"))

    # 3. L'onglet d'Alice, sans rien toucher, affiche maintenant la partie de Bob.
    alice.screenshot(path=f"{OUT}/3_alice_sans_rien_faire.png")
    print("3. Onglet d'Alice (aucune action) :", alice.inner_text("#role"), "|", alice.inner_text("#wolf-mates"),
          "| joueurs :", alice.inner_text("#players").replace("\n", " "))

    # 4. Alice ferme la fenêtre de fin (F12 > supprimer l'élément, ou ici en une ligne)
    #    et joue à la place de Bob avec les boutons normaux de l'interface.
    alice.evaluate("document.getElementById('end').remove()")
    alice.screenshot(path=f"{OUT}/4_alice_fenetre_de_fin_retiree.png")
    victime = alice.query_selector_all("#targets button")[0]
    nom = victime.inner_text(); victime.click()
    alice.click("#buttons .btn-primary")       # « Dévorer »
    time.sleep(1.5)
    bob.screenshot(path=f"{OUT}/5_bob_apres_le_coup_joue_par_alice.png")
    print(f"4. Alice a cliqué « Dévorer » sur {nom}.")
    print("5. Salon des loups côté Bob :", bob.inner_text("#wolf-log").replace("\n", " | ")[-160:])
    nav.close()
