"""Contrôles système propres au jeu, lancés par `manage.py check` et au démarrage du
serveur ; ceux marqués `deploy=True` seulement par `manage.py check --deploy`.

RGPD-02 : en production, les mentions légales et le moyen d'exercer ses droits
ne doivent pas pouvoir rester vides.
COUT-05 : sans clé de fournisseur d'IA, les IA ne peuvent pas jouer.
"""

from django.conf import settings
from django.core import checks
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


def _no_ai_provider() -> bool:
    """Vrai quand de vraies IA sont attendues (pas FAKE_AI) sans aucune clé de fournisseur."""
    if settings.FAKE_AI:
        return False
    from agents.client import GroqClient, OpenRouterClient

    return not any(cls().configured for cls in (GroqClient, OpenRouterClient))


_NO_PROVIDER_MSG = "Aucun fournisseur d'IA configuré : GROQ_API_KEY et OPENROUTER_API_KEY sont vides."


@register()
def ai_provider_keys_check(app_configs, **kwargs):
    """COUT-05, en développement (DEBUG) : avertissement au lancement du serveur.

    Pas d'erreur ici : elle bloquerait aussi `manage.py test` sur une machine
    sans clé. Une partie lancée quand même affiche le bandeau « IA injoignables ».
    """
    if not settings.DEBUG or not _no_ai_provider():
        return []
    return [checks.Warning(
        _NO_PROVIDER_MSG,
        hint="Renseigner au moins GROQ_API_KEY dans .env, ou lancer avec FAKE_AI=1 pour une IA scriptée.",
        id="game.W001",
    )]


@register(deploy=True)
def ai_provider_keys_deploy_check(app_configs, **kwargs):
    """COUT-05, au déploiement : sans clé, chaque partie se jouerait sans IA.

    Erreur, comme game.E001 : le build Render (`check --deploy --fail-level ERROR`)
    échoue au lieu de mettre en ligne un jeu inutilisable. FAKE_AI=1 reste possible
    pour une démonstration sans clé.
    """
    if not _no_ai_provider():
        return []
    return [Error(
        _NO_PROVIDER_MSG,
        hint="Renseigner au moins GROQ_API_KEY dans le dashboard Render (render.yaml).",
        id="game.E002",
    )]
