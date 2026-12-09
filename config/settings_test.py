"""Réglages de la suite de tests (pytest-django, voir pytest.ini).

Hors DEBUG, config/settings.py refuse de démarrer sans DJANGO_SECRET_KEY
(SEC-03) : les tests reçoivent une clé jetable, jamais utilisée ailleurs.
"""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "cle-de-test-uniquement-ne-pas-utiliser-en-production")

from config.settings import *  # noqa: E402, F403
