from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# Longueur maximale d'un message dans le chat, humain comme IA (COUT-02) :
# au-delà, le message gonfle l'affichage et le coût de tous les appels suivants.
MAX_MESSAGE_LEN = 500


class Role(str, Enum):
    LOUP = "loup"
    SORCIERE = "sorciere"
    VILLAGEOIS = "villageois"


class Camp(Enum):
    LOUPS = "loups"
    VILLAGEOIS = "villageois"


class Phase(Enum):
    NUIT_LOUPS = "nuit_loups"
    NUIT_SORCIERE = "nuit_sorciere"
    JOUR_DEBAT = "jour_debat"
    JOUR_VOTE = "jour_vote"
    TERMINEE = "terminee"


class ActionType(Enum):
    NIGHT_KILL_TARGET = "night_kill_target"
    WITCH_HEAL = "witch_heal"
    WITCH_POISON = "witch_poison"
    DAY_VOTE = "day_vote"


ROLE_TO_CAMP: dict[Role, Camp] = {
    Role.LOUP: Camp.LOUPS,
    Role.SORCIERE: Camp.VILLAGEOIS,
    Role.VILLAGEOIS: Camp.VILLAGEOIS,
}


@dataclass
class Player:
    id: str
    pseudo: str
    is_human: bool
    role: Role
    personality: str | None
    alive: bool = True
    witch_heal_used: bool = False
    witch_poison_used: bool = False


@dataclass
class GameState:
    players: dict[str, Player]
    phase: Phase
    cycle: int
    main_room_log: list[dict] = field(default_factory=list)
    wolf_room_log: list[dict] = field(default_factory=list)
    last_wolf_target: str | None = None
    winner: Camp | None = None
    # Actions de nuit secrètes, par joueur : {"cycle", "type", "target"}.
    # Seul leur auteur les retrouve dans son contexte (FON-08).
    night_actions: dict[str, list[dict]] = field(default_factory=dict)
    # Débat en cours (COUT-01) : numéro du tour de parole (0 hors débat) et nombre
    # de tours prévus ; un numéro supérieur au maximum désigne le droit de réponse
    # de l'humain. Sert à l'affichage (« tour 1/2 ») et à la consigne du joueur.
    debate_round: int = 0
    debate_max_rounds: int = 0
    # Fenêtre d'historique (COUT-03) : position, dans main_room_log, de chaque
    # lever du jour, et dans wolf_room_log, du début de la nuit des loups en cours.
    day_log_starts: list[int] = field(default_factory=list)
    wolf_night_log_start: int = 0

    def record_night_action(self, player_id: str, action_type: str, target: str) -> None:
        self.night_actions.setdefault(player_id, []).append(
            {"cycle": self.cycle, "type": action_type, "target": target}
        )

    def alive_ids(self) -> list[str]:
        return [pid for pid, p in self.players.items() if p.alive]

    def wolves(self) -> list[Player]:
        return [p for p in self.players.values() if p.role == Role.LOUP]

    def get(self, player_id: str) -> Player:
        return self.players[player_id]
