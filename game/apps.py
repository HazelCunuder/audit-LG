from django.apps import AppConfig


class GameConfig(AppConfig):
    name = "game"

    def ready(self) -> None:
        from game import checks  # noqa: F401  (enregistre les contrôles système)
