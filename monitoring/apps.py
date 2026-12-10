from django.apps import AppConfig


class MonitoringConfig(AppConfig):
    name = "monitoring"
    verbose_name = "Suivi des coûts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        # Contrôles de déploiement du projet (config/checks.py), lancés par `check --deploy`.
        from config import checks  # noqa: F401
