import sys, time
from playwright.sync_api import sync_playwright
from axe_playwright_python.sync_playwright import Axe
BASE = f"http://127.0.0.1:{sys.argv[1]}"
axe = Axe()
def report(label, page):
    r = axe.run(page)
    v = r.response["violations"]
    print(f"[{label}] violations axe : {len(v)}")
    for x in v:
        print("   ", x["id"], x["impact"], "|", x["help"], "|", [n["target"] for n in x["nodes"]][:4])
        for n in x["nodes"][:3]:
            print("       ", n.get("failureSummary", "").replace("\n", " ")[:220])
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/home/hazel/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome")
    ctx = b.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_init_script("window.confirm = () => true;")
    page = ctx.new_page()
    for path in ("/", "/confidentialite/", "/mentions-legales/"):
        page.goto(BASE + path); page.wait_for_timeout(300); report(path, page)
    page.goto(BASE + "/")
    page.fill("input[name=pseudo]", "AxeTest"); page.click("fieldset label:has(input[value=loup])"); page.click("button[type=submit]")
    page.wait_for_url("**/jouer/")
    page.wait_for_selector("#form:not(.hidden)", timeout=20000)
    # provoque le message d'erreur du formulaire (texte rouge sur le panneau)
    page.locator("#buttons button", has_text="Discuter sans voter").click()
    page.wait_for_timeout(300)
    report("/jouer/ (nuit, erreur affichée)", page)
    page.screenshot(path="audit/preuves/contre_audit/sorties/axe_jouer_erreur.png")
    b.close()
