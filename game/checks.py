"""Contrôles système propres au jeu, lancés par `manage.py check --deploy`.

RGPD-02 : en production, les mentions légales et le moyen d'exercer ses droits
ne doivent pas pouvoir rester vides.
"""

from django.conf import settings
from django.core.checks import Error, register

REQUIRED_IN_PRODUCTION = {
    "PRIVACY_CONTACT_EMAIL": "adresse de contact pour exercer ses droits RGPD",
    "LEGAL_PUBLISHER": "nom de l'éditeur du site (mentions légales)",
    "LEGAL_PUBLISHER_ADDRESS": "adresse de l'éditeur (mentions légales)",
    "LEGAL_PUBLICATION_DIRECTOR": "directeur de la publication (mentions légales)",
}


@register(deploy=True)
def legal_settings_check(app_configs, **kwargs):
    return [
        Error(
            f"{name} est vide : {label}.",
            hint=f"Définir la variable d'environnement {name} (render.yaml / dashboard Render).",
            id="game.E001",
        )
        for name, label in REQUIRED_IN_PRODUCTION.items()
        if not str(getattr(settings, name, "")).strip()
    ]
