"""Réglages Django : un seul process, état de partie en mémoire.

La base de données ne sert qu'au suivi des coûts en jetons (app `monitoring`).
"""

import logging
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from agents.client import DEFAULT_TOKEN_BUDGET, default_daily_token_budget
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Le fichier .env du poste sert au développement local. Les réglages de test
# (config/settings_test.py) le désactivent avec DJANGO_DOTENV=0 : sinon les tests
# dépendraient des clés et des modèles de chacun, et passeraient en local tout en
# échouant en CI (QUAL-20).
if os.environ.get("DJANGO_DOTENV", "1") != "0":
    load_dotenv(BASE_DIR / ".env")

def _env_number(name: str, default, minimum, cast):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = cast(raw)
    except ValueError:
        value = None
    if value is None or value < minimum:
        logging.getLogger("config").warning(
            "%s=%r invalide (nombre >= %s attendu) : valeur par défaut %s utilisée.", name, raw, minimum, default
        )
        return default
    return value


def env_int(name: str, default: int, minimum: int = 0) -> int:
    """Entier lu dans l'environnement, avec repli sur `default` si la valeur est absente,
    invalide ou inférieure à `minimum` (avertissement au démarrage plutôt qu'un plantage)."""
    return _env_number(name, default, minimum, int)


def env_float(name: str, default: float, minimum: float = 0.0) -> float:
    """Comme env_int, pour une durée en secondes qui peut être décimale (QUAL-27 :
    « 75s » ou « 2,5 » empêchaient le site de démarrer)."""
    return _env_number(name, default, minimum, float)


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
# Hors DEBUG, la clé est obligatoire : une valeur par défaut écrite dans le dépôt
# serait publique et permettrait de fabriquer des cookies de session (SEC-03).
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY est obligatoire hors DEBUG. En local, définir DJANGO_DEBUG=1 "
            "ou une clé dans .env ; sur Render, elle est générée par render.yaml."
        )
    SECRET_KEY = "dev-insecure-key"

# « testserver » n'est plus listé : le client de test de Django l'ajoute lui-même.
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
ALLOWED_HOSTS += [h for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h]
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if "." in h]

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
    # Limite les tentatives de connexion à l'admin (SEC-05).
    "axes",
    "django_tailwind_cli",
    "game",
    "monitoring",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # En dernier, comme le demande django-axes.
    "axes.middleware.AxesMiddleware",
]

# --- Admin (SEC-05) ---
# Adresse de l'admin : non triviale en production (DJANGO_ADMIN_URL, ex. « gestion-7f3k2/ »).
# Sans la variable hors DEBUG, `check --deploy` le signale (config/checks.py).
ADMIN_URL = os.environ.get("DJANGO_ADMIN_URL", "").strip("/")
ADMIN_URL = f"{ADMIN_URL or 'admin'}/"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# django-axes : 5 échecs pour un même identifiant bloquent ce compte pendant 1 h.
# Le blocage se fait par identifiant et non par adresse IP : derrière le proxy de
# Render, l'adresse vue par Django n'est pas fiable et pourrait être falsifiée.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1  # heures
AXES_LOCKOUT_PARAMETERS = ["username"]
AXES_RESET_ON_SUCCESS = True
# Le blocage n'utilise pas l'adresse IP : axes ne l'enregistre donc pas en base, et
# ne journalise pas les connexions réussies. La page de confidentialité (RGPD-01)
# annonce que l'adresse IP n'est jamais écrite sur disque.
AXES_CLIENT_IP_CALLABLE = lambda request: None  # noqa: E731
AXES_DISABLE_ACCESS_LOG = True
# axes.W006 conseille d'ajouter l'adresse IP : écarté volontairement (voir ci-dessus).
SILENCED_SYSTEM_CHECKS = ["axes.W006"]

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

# --- HTTPS (SEC-06) ---
# Hors DEBUG, le site n'est servi qu'en HTTPS. Render (comme Cloudflare) termine
# TLS et transmet le protocole d'origine dans X-Forwarded-Proto.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    # Le contrôle de santé de Render interroge le service directement, en HTTP.
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # HSTS court au départ (1 h) : on l'allonge une fois le HTTPS confirmé en production.
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # Pas de « preload » : réservé aux domaines racines, impossible sur *.onrender.com.
    SILENCED_SYSTEM_CHECKS = [*SILENCED_SYSTEM_CHECKS, "security.W021"]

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



# --- Coupe-circuit des appels IA sans base (QUAL-28) ---
# AI_CALLS_ENABLED=0 coupe les appels IA même si la base (et le réglage de l'admin)
# est injoignable ou expirée. Sur Render, changer la variable redémarre le service.
AI_CALLS_ENABLED = os.environ.get("AI_CALLS_ENABLED", "1").strip() != "0"

# --- Partie ---
# Délai accordé à l'humain pour agir (spec : 60 à 90 s, avec décompte visible).
HUMAN_TIMEOUT_S = env_int("HUMAN_TIMEOUT_S", 75, minimum=1)
DEBATE_DURATION_S = env_int("DEBATE_DURATION_S", 180, minimum=1)
# Budget de jetons d'une partie (COUT-01) : au-delà, les IA passent leur tour et le
# joueur en est informé. Une partie normale en consomme moins de 90 000. 0 = IA muettes.
AI_TOKEN_BUDGET = env_int("AI_TOKEN_BUDGET", DEFAULT_TOKEN_BUDGET)
# QUAL-25 : une partie en cours qui n'avance plus depuis ce délai fait répondre 503 à
# /healthz/, et Render redémarre le service. Bien au-dessus de l'attente légitime la
# plus longue (délai humain de 75 s, tour d'IA de 40 s au plus avec la relance).
GAME_STALL_S = env_int("GAME_STALL_S", 300, minimum=60)
# Budget de jetons de tout le site sur 24 heures glissantes (COUT-06) : au-delà,
# l'accueil l'annonce et aucune nouvelle partie n'est lancée. Le quota gratuit des
# fournisseurs est partagé par tous les joueurs. Par défaut : quota gratuit de Groq
# moins un budget de partie (450 000). 0 = aucune nouvelle partie.
AI_DAILY_TOKEN_BUDGET = env_int("AI_DAILY_TOKEN_BUDGET", default_daily_token_budget(AI_TOKEN_BUDGET))
# Sans client WebSocket connecté depuis ce délai, la partie est abandonnée (économise les jetons IA).
IDLE_ABANDON_S = env_float("IDLE_ABANDON_S", 30.0, minimum=0.1)
PHASE_PAUSE_S = env_float("PHASE_PAUSE_S", 2.5)
# FON-11 : durée minimale de la phase d'une sorcière IA vivante, qu'il lui reste
# 0, 1 ou 2 potions, pour que le chrono ne trahisse pas ses potions. Couvre deux
# appels d'IA ordinaires ; une phase plus lente que ce délai reste perceptible.
WITCH_PHASE_S = env_float("WITCH_PHASE_S", 12.0)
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
MINIMUM_AGE = env_int("MINIMUM_AGE", 15, minimum=1)
FAKE_AI = os.environ.get("FAKE_AI", "0") == "1"
FAKE_AI_DELAY_S = env_float("FAKE_AI_DELAY_S", 0.4)

# SEC-19 : version figée de l'exécutable Tailwind. Avec « latest », chaque build
# téléchargeait la dernière version publiée, sans contrôle. render.yaml vérifie
# aussi son empreinte SHA-256 avant de l'exécuter : à mettre à jour avec la version.
TAILWIND_CLI_VERSION = "4.3.5"
TAILWIND_CLI_SRC_CSS = str(BASE_DIR / "game" / "styles" / "source.css")
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"
TAILWIND_CLI_ASSETS_ROOT = str(BASE_DIR / "assets")
