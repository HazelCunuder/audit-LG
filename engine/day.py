from __future__ import annotations

import random
import re
from collections import Counter
from functools import partial
from typing import Callable

from engine.actions import validated_target
from engine.context import build_context
from engine.fallback import pick_vote_fallback
from engine.models import ActionType, GameState
from engine.provider import ActionProvider, request_with_retry

# Nombre maximal de tours de parole par joueur et par jour (COUT-01). Sans ce
# plafond, le débat ne s'arrêtait qu'à la fin du temps imparti : quand
# l'humain était mort, les IA se répondaient sans pause et un seul débat de
# 180 s coûtait environ 300 appels LLM. Le temps reste une borne secondaire.
DEBATE_MAX_ROUNDS = 2


def speaking_order(state: GameState) -> list[str]:
    """Joueurs vivants, en commençant par un joueur différent chaque jour.

    L'ordre de création place l'humain en premier : sans rotation, il ouvrait
    chaque débat sans information et votait toujours le premier (FON-07). Le
    décalage suit le numéro du jour, et le jour 1 ne commence pas par l'humain.
    """
    alive_ids = state.alive_ids()
    if not alive_ids:
        return []
    offset = state.cycle % len(alive_ids)
    return alive_ids[offset:] + alive_ids[:offset]


def _take_turn(state: GameState, provider: ActionProvider, player_id: str) -> bool:
    """Un tour de parole : un seul appel au fournisseur. Retourne True si le joueur a parlé."""
    context = build_context(state, state.get(player_id), [])
    response = provider.get_action(player_id, context)
    message = response.get("message") if response is not None else None
    if message:
        state.main_room_log.append({"author": player_id, "text": message})
    return bool(message)


def run_debate_round_robin(
    state: GameState,
    provider: ActionProvider,
    is_time_up: Callable[[], bool],
    max_rounds: int = DEBATE_MAX_ROUNDS,
) -> None:
    """Mène le débat public : au plus `max_rounds` tours de parole par joueur vivant, à la ronde.

    Avant chaque tour de joueur, vérifie is_time_up() et retourne
    immédiatement si c'est le cas. Chaque tour est un seul appel (sans
    relance) à provider.get_action ; une réponse absente ou sans message
    "passe" ce tour-là. Un message non vide est ajouté à main_room_log et
    remet à zéro le compteur de passes consécutives ; une passe
    l'incrémente. Le débat s'arrête au premier des trois événements :
    temps écoulé, un tour complet où tous les joueurs vivants passent, ou
    `max_rounds` tours de parole effectués. Le nombre d'appels aux IA est
    donc borné à `max_rounds` par IA vivante, quelle que soit la vitesse
    des réponses.

    Après le dernier tour, l'humain vivant reçoit un droit de réponse si
    quelqu'un a parlé depuis sa dernière intervention : sans lui, il ne
    pourrait pas répondre à une accusation lancée en fin de débat. Ce tour
    supplémentaire ne coûte aucun appel aux IA.

    `state.debate_round` indique le tour en cours (max_rounds + 1 pour le
    droit de réponse) et revient à 0 à la fin du débat.
    """
    # Le village débat à voix haute dans le salon principal, à tour de
    # rôle, jusqu'à ce que le temps soit écoulé, que tout le monde passe ou
    # que chacun ait épuisé ses tours de parole.
    alive_ids = speaking_order(state)
    if not alive_ids:
        return

    human_ids = [pid for pid in alive_ids if state.get(pid).is_human]
    state.debate_max_rounds = max_rounds
    pass_streak = 0
    spoken_since_human = False  # quelqu'un a-t-il parlé depuis le dernier tour de l'humain ?
    try:
        for round_number in range(1, max_rounds + 1):
            state.debate_round = round_number
            for player_id in alive_ids:
                if is_time_up():
                    return
                spoke = _take_turn(state, provider, player_id)
                if player_id in human_ids:
                    spoken_since_human = False
                elif spoke:
                    spoken_since_human = True
                if spoke:
                    pass_streak = 0
                else:
                    pass_streak += 1
                    if pass_streak >= len(alive_ids):
                        return

        # Droit de réponse de l'humain, seulement s'il y a quelque chose à quoi répondre.
        if human_ids and spoken_since_human and not is_time_up():
            state.debate_round = max_rounds + 1
            for player_id in human_ids:
                _take_turn(state, provider, player_id)
    finally:
        state.debate_round = 0


_SHORT_NAME = re.compile(r"[\w-]+( [\w-]+)?", re.UNICODE)


def vote_error(state: GameState, player_id: str, response: dict) -> str | None:
    """Pourquoi cette réponse ne donne pas de vote valide, dit au votant ; None si le vote est valide (FON-03).

    La règle reste celle de validated_target : cette fonction ne fait que
    l'expliquer, pour que le votant puisse corriger sa réponse à la relance.
    """
    if validated_target(state, player_id, response, ActionType.DAY_VOTE) is not None:
        return None
    action = response.get("action") or {}
    target = action.get("target")
    if action.get("type") != ActionType.DAY_VOTE.value or not target:
        return f"tu n'as désigné personne, or le vote est obligatoire (action « {ActionType.DAY_VOTE.value} »)."
    if target == player_id:
        return "tu ne peux pas voter contre toi-même."
    # La cible vient du modèle : on ne la recopie dans le prompt que si c'est un
    # nom court, pour ne pas renvoyer à l'IA un texte qui ressemble à une consigne.
    if isinstance(target, str) and len(target) <= 30 and _SHORT_NAME.fullmatch(target):
        return f"« {target} » n'est l'identifiant d'aucun autre joueur vivant."
    return "ta cible n'est l'identifiant d'aucun autre joueur vivant."


def collect_votes(
    state: GameState,
    provider: ActionProvider,
    rng: random.Random | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Recueille un vote obligatoire auprès de chaque joueur vivant.

    Chaque joueur a droit à une relance (attempts=2) puisque le vote est
    obligatoire : réponse absente, ou vote invalide avec la raison du refus
    (FON-03). Faute de vote valide, pick_vote_fallback en attribue un
    d'office et le votant est enregistré dans fallback_used : le vote
    reste obligatoire dans tous les cas.
    """
    # Chaque joueur encore en vie vote publiquement pour éliminer un
    # autre joueur ; le vote est obligatoire, jamais contre soi-même.
    if rng is None:
        rng = random.Random()

    alive_ids = speaking_order(state)
    votes: dict[str, str] = {}
    fallback_used: list[str] = []

    for player_id in alive_ids:
        player = state.get(player_id)
        context = build_context(state, player, [ActionType.DAY_VOTE.value])
        response = request_with_retry(
            provider, player_id, context, attempts=2,
            error_for=partial(vote_error, state, player_id),
        )

        target = validated_target(state, player_id, response, ActionType.DAY_VOTE)
        if target is None:
            # Pas de vote exploitable : le moteur en attribue un d'office,
            # de préférence sur un joueur déjà soupçonné ce tour-ci.
            target = pick_vote_fallback(votes, alive_ids, rng, voter_id=player_id)
            fallback_used.append(player_id)
        elif (response or {}).get("scripted"):
            # IA-03 : vote tiré par l'IA scriptée (coupe-circuit actif), annoncé
            # comme vote par défaut : ce n'est pas un choix de l'IA.
            fallback_used.append(player_id)

        votes[player_id] = target

    return votes, fallback_used


def resolve_vote(votes: dict[str, str]) -> str | None:
    """Dépouille le vote du jour : le joueur avec le plus de voix, sans égalité, est éliminé.

    Une égalité sur le meilleur score, quelle que soit sa taille (deux,
    trois joueurs ou plus), n'élimine personne.
    """
    # Dépouillement : le village écarte le joueur le plus voté, à moins
    # qu'il n'y ait égalité, auquel cas personne n'est éliminé ce jour-là.
    tally = Counter(votes.values())
    if not tally:
        return None

    top_count = max(tally.values())
    leaders = [candidate for candidate, count in tally.items() if count == top_count]

    if len(leaders) == 1:
        return leaders[0]
    return None
