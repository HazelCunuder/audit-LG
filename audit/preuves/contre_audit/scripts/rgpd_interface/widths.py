import json, sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/home/hazel/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome")
    for w in (390, 640, 768, 1024, 1100, 1150, 1280):
        pg = b.new_page(viewport={"width": w, "height": 800}); pg.goto(f"http://127.0.0.1:{sys.argv[1]}/")
        r = pg.evaluate("""() => [...document.querySelectorAll('fieldset label')].filter(l => l.scrollWidth > l.clientWidth).map(l => l.innerText.trim())""")
        print(w, "libellés qui débordent :", r)
        pg.close()
