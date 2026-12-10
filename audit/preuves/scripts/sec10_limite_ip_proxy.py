"""SEC-10 — Derrière le proxy de Render, la limite « 3 parties par IP et par heure »
(correctif de SEC-02) devient « 3 parties par heure pour tout le site ».

render.yaml lance `daphne -b 0.0.0.0 -p $PORT config.asgi:application`, sans
`--proxy-headers`. game/views.py::_client_ip lit REMOTE_ADDR, qui est alors
l'adresse du proxy de Render pour TOUS les visiteurs.

Partie 1 : quatre visiteurs différents, chacun avec sa propre adresse dans
X-Forwarded-For (comme les ajoute le proxy), derrière la même REMOTE_ADDR.
Partie 2 : ajouter `--proxy-headers` ne suffit pas. Daphne retient alors la
PREMIÈRE adresse de X-Forwarded-For, que le client écrit lui-même.
"""
from _commun import setup, verdict

setup()

from django.test import Client, override_settings  # noqa: E402
from daphne.utils import parse_x_forwarded_for  # noqa: E402

from game.session import session, start_limiter  # noqa: E402

PROXY = "10.201.7.3"  # adresse interne du répartiteur de charge, vue par Daphne

with override_settings(MAX_GAMES_PER_IP_PER_HOUR=3):  # valeur par défaut avec de vraies IA
    start_limiter.clear()
    results = []
    for n in range(1, 5):
        session.abandon()  # la partie précédente est finie : le serveur est libre
        client = Client(REMOTE_ADDR=PROXY, HTTP_X_FORWARDED_FOR=f"198.51.100.{n}")
        where = client.post("/nouvelle-partie/", {"pseudo": f"Joueur{n}", "role": "loup"})["Location"]
        results.append(where)
        print(f"visiteur {n} (198.51.100.{n}, personne différente) → {where}")
    session.abandon()
    start_limiter.clear()

verdict("erreur=limite" in results[3],
        "le 4e visiteur de l'heure est refusé alors qu'il n'a lancé aucune partie : "
        "un seul visiteur qui lance 3 parties bloque tout le site pendant une heure")

forged = {b"x-forwarded-for": [b"1.2.3.4, 198.51.100.66"]}  # en-tête forgé + adresse ajoutée par le proxy
addr, _ = parse_x_forwarded_for(forged, original_addr=[PROXY, 0])
print(f"\nAvec --proxy-headers, X-Forwarded-For « 1.2.3.4, 198.51.100.66 » → Daphne retient {addr[0]}")
verdict(addr[0] == "1.2.3.4",
        "avec --proxy-headers, l'adresse retenue est celle choisie par le client : la limite est contournable")
