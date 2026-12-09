"""Ce que chaque agent voit de la partie, construit à un seul endroit.

Tous les agents reçoivent la même structure de contexte ; seules changent
les informations réservées à leur rôle. Centraliser la construction ici
garantit qu'un villageois ne peut pas recevoir par accident le salon des
loups : la règle de visibilité n'est écrite qu'une fois, et c'est le
moteur qui la détient (voir le tableau "schéma mémoire par agent" du
document de design).
"""

from __future__ import annotations

from engine.models import GameState, Phase, Player, Role


# Fenêtre d'historique (COUT-03) : nombre de jours dont les discussions sont
# transmises en entier (le jour en cours et la veille).
HISTORY_DAYS = 2
OLDER_DISCUSSIONS_NOTE = (
    "Les discussions des jours plus anciens ne sont plus reprises : "
    "seuls les faits (morts, rôles révélés, votes) sont gardés."
)


def visible_main_log(state: GameState) -> list[dict]:
    """Le salon principal tel qu'envoyé à une IA (COUT-03).

    Les annonces du moteur (morts, rôles, votes, éliminations) sont toujours
    gardées : elles forment le résumé des jours passés, sans appel au LLM. Les
    messages des joueurs ne le sont que depuis le début de la veille. Sans
    cette fenêtre, chaque appel renvoyait toute la partie : environ 530 jetons
    de plus par jour de débat.
    """
    log = state.main_room_log
    starts = state.day_log_starts
    if len(starts) < HISTORY_DAYS:
        return list(log)
    cutoff = starts[-HISTORY_DAYS]
    older = log[:cutoff]
    facts = [entry for entry in older if entry.get("author") is None]
    if len(facts) == len(older):
        return list(log)  # rien n'a été retiré
    return facts + [{"author": None, "text": OLDER_DISCUSSIONS_NOTE}] + list(log[cutoff:])


def build_context(
    state: GameState,
    player: Player,
    legal_action_types: list[str],
    wolf_target_tonight: str | None = None,
) -> dict:
    """Construit le contexte envoyé à un agent pour qu'il décide de son action."""
    is_wolf = player.role == Role.LOUP

    context = {
        "phase": state.phase.value,
        # Numéro de la nuit et du jour en cours (la nuit 1 précède le jour 1).
        "cycle": state.cycle,
        "self_role": player.role.value,
        # Un loup connaît ses alliés encore vivants ; personne d'autre.
        "known_wolf_ids": (
            [w.id for w in state.wolves() if w.alive and w.id != player.id] if is_wolf else []
        ),
        "alive_players": [
            {"id": p.id, "pseudo": p.pseudo} for p in state.players.values() if p.alive
        ],
        # Le rôle d'un mort est révélé à tout le village (comme pour l'humain à l'écran).
        "dead_players": [
            {"id": p.id, "pseudo": p.pseudo, "role": p.role.value}
            for p in state.players.values() if not p.alive
        ],
        "main_room_log": visible_main_log(state),
        # Seuls les loups voient leur salon privé, et seulement la nuit où ils s'y
        # concertent (FON-02). Le jour, un loup IA n'avait qu'une consigne pour ne
        # pas le recopier dans le débat public ; il ne reçoit plus qu'un résumé
        # factuel de ses nuits (my_night_actions : les cibles désignées).
        # La nuit, seulement la concertation en cours : les nuits passées sont déjà
        # résumées dans my_night_actions (COUT-03).
        "wolf_room_log": (
            state.wolf_room_log[state.wolf_night_log_start:]
            if is_wolf and state.phase == Phase.NUIT_LOUPS else None
        ),
        "legal_action_types": legal_action_types,
        # Ses propres actions de nuit secrètes (potions) : sans elles, une
        # sorcière qui avait sauvé quelqu'un lisait « Personne n'est mort »
        # sans savoir que c'était grâce à elle (FON-08). Jamais celles des autres.
        "my_night_actions": [dict(a) for a in state.night_actions.get(player.id, [])],
    }

    # Information réservée à la sorcière, la nuit : qui les loups ont désigné.
    if wolf_target_tonight is not None:
        context["wolf_target_tonight"] = wolf_target_tonight

    return context
