"""Réglages de la suite de tests (pytest-django, voir pytest.ini).

Hors DEBUG, config/settings.py refuse de démarrer sans DJANGO_SECRET_KEY
(SEC-03) : les tests reçoivent une clé jetable, jamais utilisée ailleurs.
"""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "cle-de-test-uniquement-ne-pas-utiliser-en-production")

from config.settings import *  # noqa: E402, F403

# Le client de test parle en HTTP : la redirection HTTPS (SEC-06) est vérifiée
# à part, dans tests/test_settings.py, avec les réglages de production.
SECURE_SSL_REDIRECT = False

# config.asgi lit ALLOWED_HOSTS à l'import, avant que Django n'ajoute « testserver »
# pour les tests : il faut donc le déclarer ici pour les WebSockets de test.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "testserver"]  # noqa: F405

# Hachage rapide des mots de passe : les tests de connexion à l'admin (SEC-05)
# en créent et en vérifient beaucoup. Jamais utilisé en dehors des tests.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Pas d'attente fixe pendant la phase de la sorcière (FON-11) : elle est vérifiée
# à part, dans tests/engine/test_witch_phase_duration.py.
WITCH_PHASE_S = 0
