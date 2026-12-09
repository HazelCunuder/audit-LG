"""Initialise Django pour les scripts de preuve (IA scriptée, délais courts).

Les scripts de ce dossier ne modifient pas le code audité : ils l'importent et
le pilotent pour reproduire chaque constat du rapport. Lancer depuis la racine :
    python audit/preuves/scripts/<script>.py
"""
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def setup(**env):
    defaults = {
        # Réglages de test : clé jetable, « testserver » autorisé, pas de redirection HTTPS.
        "DJANGO_SETTINGS_MODULE": "config.settings_test",
        "FAKE_AI": "1",
        "FAKE_AI_DELAY_S": "0",
        "PHASE_PAUSE_S": "0",
        "HUMAN_TIMEOUT_S": "30",
        "DEBATE_DURATION_S": "5",
        # Clé jetable : depuis SEC-03, Django refuse de démarrer sans clé hors DEBUG.
        "DJANGO_SECRET_KEY": os.environ.get("DJANGO_SECRET_KEY", "cle-des-scripts-de-preuve"),
    }
    defaults.update({k: str(v) for k, v in env.items()})
    for key, value in defaults.items():
        os.environ[key] = value
    warnings.filterwarnings("ignore", message="No directory at")
    import django

    django.setup()


def verdict(ok: bool, label: str) -> None:
    print(("[FAILLE CONFIRMÉE] " if ok else "[non reproduit] ") + label)
