from __future__ import annotations

from engine.models import Camp, GameState, Role


def check_victory(state: GameState) -> Camp | None:
    """Retourne le camp vainqueur, ou None si la partie continue.

    Les villageois gagnent quand aucun loup n'est vivant, y compris si plus
    personne ne survit (le dernier loup et la dernière villageoise meurent la
    même nuit). Les loups ne gagnent qu'en supériorité numérique stricte sur
    les autres joueurs vivants (jamais à égalité) : à 1 contre 1, une
    sorcière qui a gardé son poison peut encore emporter le dernier loup.
    Règle validée par le studio le 2026-12-09 (FON-10), affichée sur l'accueil.
    """
    alive = [p for p in state.players.values() if p.alive]
    alive_wolves = [p for p in alive if p.role == Role.LOUP]
    if not alive_wolves:
        return Camp.VILLAGEOIS
    alive_others = [p for p in alive if p.role != Role.LOUP]
    if len(alive_wolves) > len(alive_others):
        return Camp.LOUPS
    return None
