from collections.abc import Callable
from typing import Protocol


class ActionProvider(Protocol):
    """Point de couture entre le moteur et qui décide d'une action (IA ou humain).

    Retourne un dict décrivant l'action, ou None en cas d'échec/timeout.
    """

    def get_action(self, player_id: str, context: dict) -> dict | None: ...


def request_with_retry(
    provider: ActionProvider,
    player_id: str,
    context: dict,
    attempts: int = 2,
    error_for: Callable[[dict], str | None] | None = None,
) -> dict | None:
    """Appelle provider.get_action jusqu'à `attempts` fois.

    Une réponse absente (échec, délai dépassé) est redemandée telle quelle.
    Avec `error_for`, une réponse présente mais inutilisable (par exemple un
    vote dont la cible n'est pas valide, FON-03) est aussi redemandée : la
    raison du refus est transmise dans le contexte (`previous_error`) pour
    que le joueur puisse corriger sa réponse. Retourne la première réponse
    acceptée, sinon la dernière obtenue (que l'appelant traitera comme
    invalide).
    """
    last = None
    for _ in range(attempts):
        result = provider.get_action(player_id, context)
        if result is None:
            continue
        error = error_for(result) if error_for is not None else None
        if error is None:
            return result
        last = result
        context = {**context, "previous_error": error}
    return last
