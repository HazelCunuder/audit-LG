"""Contre-audit interface : pages statiques, CSP, sélecteur de rôle, partie complète FAKE_AI.

Usage : venv/bin/python ui_partie.py <port> <pseudo> <role:loup|sorciere|villageois|aleatoire> <largeur> <prefixe>
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

PORT, PSEUDO, ROLE, WIDTH, PREFIX = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
BASE = f"http://127.0.0.1:{PORT}"
OUT = "audit/preuves/contre_audit/sorties/"
CHROME = "/home/hazel/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome"
HEIGHT = 844 if WIDTH < 600 else 800

INIT = """
window.__csp = [];
document.addEventListener('securitypolicyviolation', e => window.__csp.push(
  e.violatedDirective + ' ' + e.blockedURI + ' ' + (e.sourceFile||'') + ':' + e.lineNumber));
window.confirm = () => true;
"""

events = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME)
    import os
    ctx = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT}, extra_http_headers={"X-Forwarded-Proto": "https"} if os.environ.get("PROD") else {})
    ctx.add_init_script(INIT)
    page = ctx.new_page()
    page.on("console", lambda m: events.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: events.append(f"pageerror: {e}"))
    page.on("requestfailed", lambda r: events.append(f"requestfailed: {r.url} {r.failure}"))
    page.on("request", lambda r: events.append(f"EXTERNAL {r.url}") if not r.url.startswith(BASE) and not r.url.startswith("ws://127.0.0.1") and not r.url.startswith("data:") else None)

    def csp(label):
        v = page.evaluate("window.__csp")
        if v:
            events.append(f"CSP[{label}]: {v}")

    # Pages statiques
    for path, name in (("/confidentialite/", "privacy"), ("/mentions-legales/", "legal"), ("/page-inexistante/", "404")):
        r = page.goto(BASE + path)
        events.append(f"GET {path} -> {r.status}")
        page.wait_for_timeout(300)
        page.screenshot(path=f"{OUT}{PREFIX}_{name}.png", full_page=True)
        csp(path)

    # Accueil + sélecteur de rôle
    page.goto(BASE + "/")
    page.wait_for_timeout(300)
    over = page.evaluate("""() => [...document.querySelectorAll('fieldset label')].map(l =>
        ({t: l.innerText.trim(), over: l.scrollWidth > l.clientWidth, sw: l.scrollWidth, cw: l.clientWidth}))""")
    events.append(f"role labels @{WIDTH}: {json.dumps(over, ensure_ascii=False)}")
    banner = page.evaluate("""() => { const e = document.querySelector('.text-blood-light');
        return e ? getComputedStyle(e).color : null; }""")
    events.append(f"bandeau couleur: {banner}")
    page.screenshot(path=f"{OUT}{PREFIX}_home.png", full_page=True)
    csp("home")

    page.fill("input[name=pseudo]", PSEUDO)
    page.click(f"fieldset label:has(input[value={ROLE}])")
    page.click("button[type=submit]")
    page.wait_for_url("**/jouer/", timeout=10000)
    events.append("partie lancée")

    t0 = time.time()
    shots = set()
    ai_badges = 0
    last_phase = None
    while time.time() - t0 < 400:
        if page.locator("#end").is_visible():
            break
        phase = page.text_content("#phase") or ""
        if phase != last_phase:
            events.append(f"{time.time()-t0:6.1f}s phase: {phase} | stats: {page.text_content('#ai-stats')}")
            last_phase = phase
        if "débat" in phase and "day" not in shots and page.locator("#main-log p.inset").count() >= 3:
            page.screenshot(path=f"{OUT}{PREFIX}_jour.png", full_page=True)
            shots.add("day")
        if "loups" in phase and "night" not in shots and page.locator("#form").is_visible():
            page.screenshot(path=f"{OUT}{PREFIX}_nuit.png", full_page=True)
            shots.add("night")
        if page.locator("#form").is_visible():
            prompt = page.text_content("#prompt") or ""
            try:
                if page.locator("#targets button").count():
                    page.locator("#targets button").first.click()
                    page.locator("#buttons button.btn-primary").click()
                elif page.locator("#buttons button", has_text="Laisser faire").count():
                    page.locator("#buttons button", has_text="Laisser faire").click()
                elif page.locator("#buttons button", has_text="Parler").count():
                    page.fill("#message", "Je trouve Ines bien silencieuse aujourd'hui.")
                    page.locator("#buttons button", has_text="Parler").click()
                events.append(f"{time.time()-t0:6.1f}s répondu à : {prompt[:60]}")
            except Exception as exc:  # formulaire remplacé pendant le clic
                events.append(f"clic raté ({prompt[:30]}): {type(exc).__name__}")
            page.wait_for_timeout(600)
        page.wait_for_timeout(250)
    # mesures pendant / fin de partie
    trunc = page.evaluate("""() => [...document.querySelectorAll('#players .truncate')].map(e =>
        ({t: e.innerText, cut: e.scrollWidth > e.clientWidth}))""")
    events.append(f"pseudos tronqués @{WIDTH}: {json.dumps(trunc, ensure_ascii=False)}")
    msgs = page.evaluate("""() => { const rows = [...document.querySelectorAll('#main-log p.inset, #main-log p.msg-mine')];
        return {total: rows.length, ia: rows.filter(r => r.querySelector('[aria-label=IA]')).length,
                mine: rows.filter(r => r.classList.contains('msg-mine')).length}; }""")
    events.append(f"messages : {msgs}")
    events.append(f"fin visible : {page.locator('#end').is_visible()} | titre : {page.text_content('#end-title')} | stats : {page.text_content('#ai-stats')}")
    page.screenshot(path=f"{OUT}{PREFIX}_fin.png", full_page=False)
    csp("play")
    browser.close()

print("\n".join(events))
