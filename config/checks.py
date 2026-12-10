"""Contrôles propres au projet, lancés par `manage.py check --deploy` (SEC-05)."""

import os

from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def admin_url_is_not_default(app_configs, **kwargs):
    if settings.DEBUG or os.environ.get("DJANGO_ADMIN_URL", "").strip("/") not in ("", "admin"):
        return []
    return [Warning(
        "L'admin est à l'adresse par défaut /admin/, connue de tous les robots.",
        hint="Définir DJANGO_ADMIN_URL (ex. « gestion-7f3k2 ») dans les variables d'environnement.",
        id="config.W001",
    )]
