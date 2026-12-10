import itertools
from collections.abc import Callable
from typing import Protocol

# Identifiants de tour (PERF-02), uniques dans le process.
_TURN_IDS = itertools.count(1)


class ActionProvider(Protocol):
    """Point de couture entre le moteur et qui décide d'une action (IA ou humain).

    Retourne un dict décrivant l'action, ou None en cas d'échec/timeout.

    `context["turn_id"]`, s'il est présent, est le même pour toutes les
    tentatives d'un même tour (relances de request_with_retry) : le temps
    accordé au joueur vaut pour le tour entier, pas pour chaque tentative.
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

    Toutes les tentatives portent le même `turn_id` (PERF-02) : une relance
    n'a que le temps qui reste au tour, elle ne le double pas.
    """
    context = {**context, "turn_id": context.get("turn_id") or next(_TURN_IDS)}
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
