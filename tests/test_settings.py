"""Réglages de sécurité de config/settings.py, vérifiés dans un process séparé
(les réglages sont lus une seule fois, à l'import)."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def subprocess_env(**env: str) -> dict:
    """Environnement d'un process neuf qui charge les réglages de production : sans les
    variables DJANGO_* du test en cours, et sans le .env du poste (QUAL-20). Sinon, une
    DJANGO_SECRET_KEY écrite dans le .env d'un développeur fausse ces tests en local."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_")}
    return {**clean, "DJANGO_DOTENV": "0", **env}


def run_settings(code: str, **env: str) -> subprocess.CompletedProcess:
    clean = subprocess_env(DJANGO_SETTINGS_MODULE="config.settings", **env)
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


def test_production_enables_https_settings():
    code = ("print(settings.SECURE_SSL_REDIRECT, settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, "
            "settings.SECURE_HSTS_SECONDS > 0, settings.SECURE_PROXY_SSL_HEADER, 'testserver' in settings.ALLOWED_HOSTS)")
    result = run_settings(code, DJANGO_DEBUG="0", DJANGO_SECRET_KEY="une-vraie-cle")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True True True True ('HTTP_X_FORWARDED_PROTO', 'https') False"


# Variables exigées en production par les mentions légales et la page de confidentialité (RGPD-01/02).
PRODUCTION_ENV = {
    "DJANGO_DEBUG": "0",
    "DJANGO_SECRET_KEY": "cle-longue-et-aleatoire-" + "k3Yq9" * 10,
    "DJANGO_ADMIN_URL": "gestion-test",
    "PRIVACY_CONTACT_EMAIL": "contact@example.org",
    "LEGAL_PUBLISHER_ADDRESS": "1 rue de l'Exemple, 75000 Paris",
    "LEGAL_PUBLICATION_DIRECTOR": "Camille Exemple",
}


# Variables du poste qui changent le résultat de `check --deploy` : elles ne doivent pas
# venir de l'environnement du développeur ou de la CI (QUAL-20 c).
AI_ENV = ("FAKE_AI", "GROQ_API_KEY", "OPENROUTER_API_KEY", "GROQ_MODELS", "OPENROUTER_MODELS")


def deploy_env(**env: str) -> dict:
    """Environnement de `check --deploy` : celui de subprocess_env (sans .env ni
    variables DJANGO_*, QUAL-20 a), sans les variables d'IA du poste, et avec l'IA
    scriptée (QUAL-20 c) : seuls les contrôles de sécurité et de configuration comptent."""
    base = {k: v for k, v in subprocess_env().items() if k not in AI_ENV}
    return {**base, "FAKE_AI": "1", **env}


def test_check_deploy_has_no_security_warning():
    # QUAL-20 c : `FAKE_AI` était hérité de l'environnement ; sans lui ni clé d'IA,
    # game.E002 faisait échouer le test. On le fixe : seuls les contrôles de sécurité comptent ici.
    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy"],
        cwd=ROOT, capture_output=True, text=True,
        env=deploy_env(**PRODUCTION_ENV),
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    # Seuls les contrôles de sécurité comptent ici : en CI, `assets/` (CSS Tailwind
    # compilé) n'existe pas et staticfiles.W004 n'a rien à voir avec SEC-06.
    assert not re.search(r"\((security|config)\.[EW]\d+\)", output), output


def test_check_deploy_fails_the_build_on_the_default_admin_url():
    # SEC-18 : même commande que le build Render, qui doit échouer.
    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "ERROR"],
        cwd=ROOT, capture_output=True, text=True,
        env=subprocess_env(DJANGO_DEBUG="0", DJANGO_SECRET_KEY="cle-longue-et-aleatoire-" + "k3Yq9" * 10),
    )
    assert "config.E001" in result.stdout + result.stderr
    assert result.returncode != 0


def test_admin_url_comes_from_the_environment():
    result = run_settings("print(settings.ADMIN_URL)", DJANGO_DEBUG="1", DJANGO_ADMIN_URL="/gestion-7f3k2/")
    assert result.stdout.strip() == "gestion-7f3k2/"


def test_health_check_is_not_redirected_to_https():
    code = ("from django.test import Client; c = Client(HTTP_HOST='localhost'); "
            "print(c.get('/healthz/').status_code, c.get('/').status_code)")
    result = run_settings(code, DJANGO_DEBUG="0", DJANGO_SECRET_KEY="une-vraie-cle")
    assert result.returncode == 0, result.stderr
    assert result.stdout.split()[-2:] == ["200", "301"]


def _check_deploy(**env):
    return subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "ERROR"],
        cwd=ROOT, capture_output=True, text=True, env=deploy_env(**{**PRODUCTION_ENV, **env}),
    )


def test_check_deploy_fails_the_build_on_a_trivial_secret_key():
    # SEC-18 : " " et "a" passaient le build (security.W009 n'est qu'un avertissement).
    for key in (" ", "a", "secret", "x" * 60):
        result = _check_deploy(DJANGO_SECRET_KEY=key)
        assert result.returncode != 0, key
        assert "config.E002" in result.stdout + result.stderr, key


def test_a_key_generated_by_render_passes_the_build():
    # Render génère 256 bits en base64 (44 caractères) : ce build-là ne doit pas échouer.
    import base64
    import secrets

    result = _check_deploy(DJANGO_SECRET_KEY=base64.b64encode(secrets.token_bytes(32)).decode())
    assert "config.E002" not in result.stdout + result.stderr
    assert result.returncode == 0, result.stdout + result.stderr
