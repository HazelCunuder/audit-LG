"""QUAL-20 : la suite de tests donne le même résultat sur tous les postes et en CI.

Avant, config/settings.py chargeait le .env du poste même pendant les tests :
trois tests passaient en local (grâce à OPENROUTER_MODELS dans .env) et
échouaient en CI, où il n'y a pas de .env.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings

ROOT = Path(__file__).resolve().parents[1]
PROVIDER_VARS = ("GROQ_API_KEY", "GROQ_MODELS", "OPENROUTER_API_KEY", "OPENROUTER_MODELS")


def dotenv_calls(module: str, **env: str) -> int:
    """Nombre d'appels à load_dotenv quand `module` est importé dans un process neuf."""
    code = (
        "import dotenv; calls = []; "
        "dotenv.load_dotenv = lambda *a, **k: calls.append(a) or True; "
        f"import {module}; print(len(calls))"
    )
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    clean.update(DJANGO_DEBUG="1", **env)
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=clean, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return int(result.stdout.strip())


def test_test_settings_never_read_the_local_env_file():
    assert dotenv_calls("config.settings_test") == 0


def test_local_development_still_reads_the_env_file():
    assert dotenv_calls("config.settings") == 1


def test_env_file_can_be_disabled_explicitly():
    assert dotenv_calls("config.settings", DJANGO_DOTENV="0") == 0


@pytest.mark.parametrize("name", PROVIDER_VARS)
def test_tests_cannot_see_real_provider_keys_or_models(name):
    # Ni le .env ni le shell du poste : aucun test ne peut appeler un vrai fournisseur.
    assert name not in os.environ


def test_tests_run_with_the_scripted_ai_like_the_ci():
    assert settings.FAKE_AI is True


def test_production_settings_tests_do_not_read_the_env_file_either():
    # Les tests de tests/test_settings.py lancent Django dans un process neuf, avec les
    # réglages de production : eux non plus ne doivent pas dépendre du .env du poste.
    from tests.test_settings import subprocess_env

    env = subprocess_env(DJANGO_DEBUG="0")
    assert env["DJANGO_DOTENV"] == "0"
    assert env["FAKE_AI"] == "1"
