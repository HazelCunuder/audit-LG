"""Validation du contrat de réponse JSON renvoyé par les agents IA joueurs.

Ce module est le seul endroit qui décide si une réponse d'agent est bien
formée. La légalité sémantique des valeurs (ex: cibler un joueur mort)
est vérifiée plus tard par engine/actions.py.
"""

import json
import re

from engine.models import MAX_MESSAGE_LEN, ActionType


class ResponseParseError(Exception):
    """Levée quand la réponse d'un agent ne correspond pas au contrat attendu."""


_TOP_KEYS = {"message", "action"}
_ACTION_KEYS = {"type", "target"}
_VALID_ACTION_TYPES = {action_type.value for action_type in ActionType}

# Le prompt général exige "Réponds toujours en français." Certains modèles
# gratuits (souvent entraînés en majorité sur du chinois) dérivent parfois
# de langue en cours de génération malgré la consigne. Un message dominé
# par des caractères CJK n'est pas un message jouable en français : on le
# supprime (message à None) tout en conservant l'action éventuelle.
_CJK_CHAR = re.compile(r"[一-鿿]")
_CJK_MESSAGE_RATIO_THRESHOLD = 0.2


def _is_dominated_by_chinese(message: str) -> bool:
    non_space = [c for c in message if not c.isspace()]
    if not non_space:
        return False
    cjk_count = sum(1 for c in non_space if _CJK_CHAR.match(c))
    return cjk_count / len(non_space) > _CJK_MESSAGE_RATIO_THRESHOLD


def parse_response(raw_text: str) -> dict:
    """Parse et valide le texte brut renvoyé par un agent.

    Retourne le dict analysé inchangé quand il correspond au contrat,
    sinon lève ResponseParseError.
    """
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ResponseParseError(f"invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ResponseParseError("top-level value must be a JSON object")
    if set(data) != _TOP_KEYS:
        raise ResponseParseError(f"expected exactly the keys {sorted(_TOP_KEYS)}")

    message = data["message"]
    if message is not None and not isinstance(message, str):
        raise ResponseParseError("'message' must be a string or null")

    action = data["action"]
    if action is not None:
        _validate_action(action)

    # Un message dérivé en chinois est supprimé, mais l'action validée est
    # conservée : la décision de jeu reste exploitable, seul le texte ne
    # l'est pas.
    if message and _is_dominated_by_chinese(message):
        return {**data, "message": None}
    if message and len(message) > MAX_MESSAGE_LEN:
        return {**data, "message": truncate_message(message)}
    return data


# Fin de phrase : ponctuation finale, éventuellement suivie de guillemets ou d'une parenthèse
# fermants, avec l'espace (insécable ou non) que la typographie française met avant « ».
_SENTENCE_END = re.compile(r"[.!?…]+(?:[ \u00a0\u202f]*[»”\"')])*")


def truncate_message(message: str, limit: int = MAX_MESSAGE_LEN) -> str:
    """Ramène un message trop long à `limit` caractères au plus (COUT-02).

    On garde les phrases complètes qui tiennent dans la limite : le message
    reste naturel et seule la fin, presque toujours une dérive du modèle
    (répétitions, emballement), est retirée. S'il n'y a pas de fin de phrase
    assez loin (une seule phrase géante), on coupe sur une fin de mot et on
    termine par « … » pour signaler que la suite manque.
    """
    if len(message) <= limit:
        return message
    window = message[:limit]
    sentence_ends = [
        m.end() for m in _SENTENCE_END.finditer(window)
        # Une vraie fin de phrase est suivie d'un espace dans le message d'origine
        # (« 3.14 » ou « etc.) » au milieu d'un mot ne comptent pas).
        if m.end() < len(message) and message[m.end()].isspace()
    ]
    if sentence_ends and sentence_ends[-1] >= limit // 2:
        return window[: sentence_ends[-1]].rstrip()
    cut = message[: limit - 1]
    space = cut.rfind(" ")
    if space > limit // 2:  # éviter de perdre la moitié du message sur un mot géant
        cut = cut[:space]
    return cut.rstrip(" ,;:.-") + "…"


def _validate_action(action) -> None:
    if not isinstance(action, dict):
        raise ResponseParseError("'action' must be an object or null")
    if set(action) != _ACTION_KEYS:
        raise ResponseParseError(f"'action' must have exactly the keys {sorted(_ACTION_KEYS)}")
    if not isinstance(action["type"], str) or action["type"] not in _VALID_ACTION_TYPES:
        raise ResponseParseError(f"unknown action type: {action['type']!r}")
    target = action["target"]
    if target is not None and not isinstance(target, str):
        raise ResponseParseError("'action.target' must be a string or null")
