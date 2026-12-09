"""Réglages de sécurité de config/settings.py, vérifiés dans un process séparé
(les réglages sont lus une seule fois, à l'import)."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_settings(code: str, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    clean.update(DJANGO_SETTINGS_MODULE="config.settings", **env)
    return subprocess.run(
        [sys.executable, "-c", "import django; django.setup(); from django.conf import settings; " + code],
        cwd=ROOT, env=clean, capture_output=True, text=True,
    )


def test_production_refuses_to_start_without_secret_key():
    result = run_settings("print(settings.SECRET_KEY)", DJANGO_DEBUG="0")
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "change-me-" not in result.stdout


def test_production_uses_the_configured_secret_key():
    result = run_settings("print(settings.SECRET_KEY)", DJANGO_DEBUG="0", DJANGO_SECRET_KEY="une-vraie-cle")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "une-vraie-cle"


def test_debug_mode_still_starts_without_secret_key():
    result = run_settings("print(settings.DEBUG)", DJANGO_DEBUG="1")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"
