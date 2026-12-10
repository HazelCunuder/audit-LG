"""Limite SEC-02 derrière un proxy : 4 visiteurs distincts (X-Forwarded-For différents),
chacun lance puis abandonne une partie. Daphne lancé comme dans render.yaml."""
import re, sys, requests
base = sys.argv[1]
for i in range(1, 5):
    s = requests.Session()
    xff = {"X-Forwarded-For": f"203.0.113.{i}", "X-Forwarded-Proto": "https"}
    r = s.get(base + "/", headers=xff)
    token = s.cookies.get("csrftoken") or re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text).group(1)
    tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text).group(1)
    r = s.post(base + "/nouvelle-partie/", data={"pseudo": f"Visiteur{i}", "role": "aleatoire", "csrfmiddlewaretoken": tok},
               headers={**xff, "Referer": base.replace("http:", "https:") + "/"}, allow_redirects=False)
    print(f"visiteur {i} (XFF 203.0.113.{i}) -> {r.status_code} Location={r.headers.get('Location')}")
    if r.headers.get("Location", "").endswith("/jouer/"):
        r2 = s.get(base + "/jouer/", headers=xff)
        tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r2.text).group(1)
        s.post(base + "/abandonner/", data={"csrfmiddlewaretoken": tok}, headers={**xff, "Referer": base.replace("http:", "https:") + "/jouer/"}, allow_redirects=False)
