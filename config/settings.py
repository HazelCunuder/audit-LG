"""Réglages Django : un seul process, état de partie en mémoire.

La base de données ne sert qu'au suivi des coûts en jetons (app `monitoring`).
"""

import logging
import os
from pathlib import Path

import dj_database_url
from agents.client import DEFAULT_TOKEN_BUDGET
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or (
    "dev-insecure-key" if DEBUG else "change-me-" + "x" * 40
)

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
ALLOWED_HOSTS += [h for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h]
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if "." in h and h != "testserver"]

INSTALLED_APPS = [
    "daphne",
    # Admin Django (/admin/) : consultation des coûts en jetons (app monitoring).
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    # Requis par l'admin (contrôles admin.E404, E406, E409), même si le jeu
    # n'affiche aucun message flash : ne pas le retirer (QUAL-14).
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "channels",
    "django_tailwind_cli",
    "game",
    "monitoring",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

# Base de données : PostgreSQL via DATABASE_URL (production), sinon SQLite local.
# L'état de partie reste en mémoire ; la base sert au suivi des coûts (monitoring).
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{(BASE_DIR / 'db.sqlite3').as_posix()}",
        conn_max_age=60,
        conn_health_checks=True,
    )
}
# Sessions dans un cookie signé : pas besoin de table de sessions.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_HTTPONLY = True

# Un seul process => couche de canaux en mémoire (pas de Redis).
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Europe/Paris"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

def env_int(name: str, default: int, minimum: int = 0) -> int:
    """Entier lu dans l'environnement, avec repli sur `default` si la valeur est absente,
    invalide ou inférieure à `minimum` (avertissement au démarrage plutôt qu'un plantage)."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = None
    if value is None or value < minimum:
        logging.getLogger("config").warning(
            "%s=%r invalide (entier >= %d attendu) : valeur par défaut %d utilisée.", name, raw, minimum, default
        )
        return default
    return value


# --- Partie ---
# Délai accordé à l'humain pour agir (spec : 60 à 90 s, avec décompte visible).
HUMAN_TIMEOUT_S = int(os.environ.get("HUMAN_TIMEOUT_S", "75"))
DEBATE_DURATION_S = int(os.environ.get("DEBATE_DURATION_S", "180"))
# Budget de jetons d'une partie (COUT-01) : au-delà, les IA passent leur tour et le
# joueur en est informé. Une partie normale en consomme moins de 90 000. 0 = IA muettes.
AI_TOKEN_BUDGET = env_int("AI_TOKEN_BUDGET", DEFAULT_TOKEN_BUDGET)
# Sans client WebSocket connecté depuis ce délai, la partie est abandonnée (économise les jetons IA).
IDLE_ABANDON_S = float(os.environ.get("IDLE_ABANDON_S", "30"))
PHASE_PAUSE_S = float(os.environ.get("PHASE_PAUSE_S", "2.5"))
# FAKE_AI=1 : IA scriptée locale, pour tester l'interface sans clé API (Groq ni OpenRouter).
# Adresse affichée sur les pages de confidentialité et de mentions légales pour
# exercer ses droits. Obligatoire en production (contrôle `check --deploy`).
PRIVACY_CONTACT_EMAIL = os.environ.get("PRIVACY_CONTACT_EMAIL", "")
# Mentions légales (LCEN, art. 1-1) : éditeur, son adresse et directeur de la
# publication. L'adresse et le directeur sont obligatoires en production.
LEGAL_PUBLISHER = os.environ.get("LEGAL_PUBLISHER", "Studio Lanterne")
LEGAL_PUBLISHER_ADDRESS = os.environ.get("LEGAL_PUBLISHER_ADDRESS", "")
LEGAL_PUBLICATION_DIRECTOR = os.environ.get("LEGAL_PUBLICATION_DIRECTOR", "")
# Âge minimum pour jouer (RGPD art. 8 ; 15 ans en France), affiché sur
# l'accueil et la page de confidentialité. Validé par le studio le 2026-12-09.
MINIMUM_AGE = int(os.environ.get("MINIMUM_AGE", "15"))
FAKE_AI = os.environ.get("FAKE_AI", "0") == "1"
FAKE_AI_DELAY_S = float(os.environ.get("FAKE_AI_DELAY_S", "0.4"))

TAILWIND_CLI_SRC_CSS = str(BASE_DIR / "game" / "styles" / "source.css")
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"
TAILWIND_CLI_ASSETS_ROOT = str(BASE_DIR / "assets")
