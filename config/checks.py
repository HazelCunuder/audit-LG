"""Contrôles propres au projet, lancés par `manage.py check --deploy` (SEC-05)."""

import os

from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security, deploy=True)
def admin_url_is_not_default(app_configs, **kwargs):
    if settings.DEBUG or os.environ.get("DJANGO_ADMIN_URL", "").strip("/") not in ("", "admin"):
        return []
    # Erreur et non avertissement (SEC-18) : le build Render lance
    # `check --deploy --fail-level ERROR`, qui ignorait l'avertissement et publiait
    # l'admin sur /admin/ quand la variable était oubliée.
    return [Error(
        "L'admin est à l'adresse par défaut /admin/, connue de tous les robots.",
        hint="Définir DJANGO_ADMIN_URL (ex. « gestion-7f3k2 ») dans les variables d'environnement.",
        id="config.E001",
    )]


# Seuil de SEC-18 : refuser les clés triviales (" ", "a", "secret"…), sans bloquer la clé
# que Render génère (`generateValue` : 256 bits en base64, soit 44 caractères). Le seuil
# de Django (50 caractères, avertissement security.W009) ferait échouer ce build-là.
SECRET_KEY_MIN_LENGTH = 32
SECRET_KEY_MIN_UNIQUE_CHARS = 5


@register(Tags.security, deploy=True)
def secret_key_is_not_trivial(app_configs, **kwargs):
    key = settings.SECRET_KEY
    if settings.DEBUG or (len(key) >= SECRET_KEY_MIN_LENGTH and len(set(key)) >= SECRET_KEY_MIN_UNIQUE_CHARS):
        return []
    # SEC-18 : `if not SECRET_KEY` (SEC-03) laissait passer " " ou "a", et W009 n'est
    # qu'un avertissement, ignoré par `check --deploy --fail-level ERROR`.
    return [Error(
        f"DJANGO_SECRET_KEY est trop simple ({len(key)} caractères, {len(set(key))} distincts).",
        hint=f"Au moins {SECRET_KEY_MIN_LENGTH} caractères aléatoires ; sur Render, laisser `generateValue: true`.",
        id="config.E002",
    )]
