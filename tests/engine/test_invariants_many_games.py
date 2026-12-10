"""Invariants des règles, vérifiés sur des milliers de parties tirées au hasard (QUAL-03).

Chaque joueur, humain compris, est joué par un « joueur chaotique » : il répond
parfois juste, parfois avec une cible illégale (lui-même, un mort, un loup), un
mauvais type d'action, ou rien du tout (toujours dans la forme du contrat :
agents/schema.py rejette en amont les réponses malformées). Le moteur doit
tenir ses règles quoi qu'on lui propose (« l'IA propose, le moteur valide »).
"""
from __future__ import annotations

import itertools
import random

import pytest

from engine.engine import GameEngine
from engine.models import Camp, Phase, Role

GAMES_PER_SETUP = 400
MAX_CYCLES = 10
ACTION_TYPES = ["night_kill_target", "witch_heal", "witch_poison", "day_vote", "inconnu"]


class ChaoticProvider:
    """Répond au hasard, souvent de travers, et vérifie qu'on n'interroge jamais un mort."""

    def __init__(self, state, rng: random.Random, human_mode: str):
        self.state = state
        self.rng = rng
        self.human_mode = human_mode
        self.dead_asked: list[tuple[str, str]] = []

    def _any_player(self) -> str:
        return self.rng.choice(list(self.state.players) + ["fantome", "", None])

    def get_action(self, player_id, context):
        player = self.state.players[player_id]
        if not player.alive:
            self.dead_asked.append((player_id, context["phase"]))
        if player.is_human and self.human_mode == "silencieux":
            return None
        roll = self.rng.random()
        if roll < 0.1:
            return None
        if roll < 0.15:
            # Formes permises par le contrat (agents/schema.py rejette les autres en amont).
            return self.rng.choice([{"message": None, "action": None}, {"message": "…", "action": None}])
        legal = context.get("legal_action_types") or []
        if roll < 0.35 or not legal:
            action_type = self.rng.choice(ACTION_TYPES)
            target = self._any_player()
        else:
            action_type = self.rng.choice(legal)
            target = self.rng.choice([p["id"] for p in context["alive_players"]])
        message = self.rng.choice([None, "", "Je soupçonne quelqu'un.", "x" * 600])
        return {"message": message, "action": {"type": action_type, "target": target}}


def _expected_winner(state):
    """Règle de victoire réécrite ici, indépendamment de engine/victory.py : village
    sans loup vivant ; loups en supériorité numérique STRICTE ; sinon la partie continue."""
    alive = [p for p in state.players.values() if p.alive]
    wolves = sum(p.role == Role.LOUP for p in alive)
    if wolves == 0:
        return Camp.VILLAGEOIS
    return Camp.LOUPS if wolves > len(alive) - wolves else None


def _play(seed: int, human_role: Role, human_mode: str):
    rng = random.Random(seed)
    engine = GameEngine(rng=random.Random(seed))
    state = engine.start("Humain", human_role)
    provider = ChaoticProvider(state, rng, human_mode)
    wolves = {p.id for p in state.wolves()}
    nights = []  # (morts de la nuit, cible des loups)
    days = []  # morts du jour
    mismatches = []  # (moment, vainqueur annoncé par le moteur, vainqueur selon la règle)

    def check(moment):
        expected = _expected_winner(state)
        found = engine.check_and_set_winner()
        if found != expected:
            mismatches.append((moment, found, expected))
        return found

    winner = check("début")
    for _ in range(MAX_CYCLES):
        if winner is not None:
            break
        alive_before = set(state.alive_ids())
        engine.run_night_cycle(provider)
        nights.append((alive_before - set(state.alive_ids()), state.last_wolf_target))
        winner = check(f"après la nuit {state.cycle}")
        if winner is not None:
            break
        alive_before = set(state.alive_ids())
        turns = itertools.count()
        # Débat borné en nombre de tours (et non en secondes) : le test reste rapide.
        engine.run_day_cycle(provider, is_time_up=lambda turns=turns: next(turns) >= 12)
        days.append(alive_before - set(state.alive_ids()))
        winner = check(f"après le jour {state.cycle}")
        if winner is not None:
            break
        state.cycle += 1
    return engine, state, provider, wolves, nights, days, winner, mismatches


SETUPS = [(role, mode) for role in (Role.LOUP, Role.SORCIERE, Role.VILLAGEOIS) for mode in ("chaotique", "silencieux")]


@pytest.mark.parametrize("human_role,human_mode", SETUPS, ids=[f"{r.value}-{m}" for r, m in SETUPS])
def test_rules_hold_over_many_random_games(human_role, human_mode):
    stats = {Camp.LOUPS: 0, Camp.VILLAGEOIS: 0, None: 0}
    for seed in range(GAMES_PER_SETUP):
        engine, state, provider, wolves, nights, days, winner, mismatches = _play(seed, human_role, human_mode)
        where = f"graine {seed}, humain {human_role.value} {human_mode}"
        stats[winner] += 1

        # Un mort n'est plus jamais interrogé : il ne parle plus et ne vote plus.
        assert provider.dead_asked == [], where
        # Rôles : toujours 2 loups, 1 sorcière, 3 villageois, exactement un humain.
        roles = sorted(p.role.value for p in state.players.values())
        assert roles == ["loup", "loup", "sorciere", "villageois", "villageois", "villageois"], where
        assert sum(p.is_human for p in state.players.values()) == 1, where

        for night, (dead, wolf_target) in enumerate(nights, start=1):
            # Au plus deux morts par nuit (victime des loups + empoisonné).
            assert len(dead) <= 2, f"{where}, nuit {night} : {dead}"
            # Les loups ne désignent jamais l'un des leurs.
            assert wolf_target not in wolves, f"{where}, nuit {night}"
        for day, dead in enumerate(days, start=1):
            # Au plus un éliminé par vote.
            assert len(dead) <= 1, f"{where}, jour {day} : {dead}"

        # Chaque potion sert au plus une fois dans toute la partie, et le drapeau suit.
        for pid, actions in state.night_actions.items():
            player = state.players[pid]
            for potion, used in (("witch_heal", player.witch_heal_used), ("witch_poison", player.witch_poison_used)):
                count = sum(a["type"] == potion for a in actions)
                assert count <= 1, f"{where} : {potion} utilisée {count} fois"
                assert used == (count == 1), f"{where} : drapeau {potion} incohérent"
            # La sorcière ne se soigne jamais elle-même.
            assert all(not (a["type"] == "witch_heal" and a["target"] == pid) for a in actions), where

        # Victoire annoncée au bon moment, ni trop tôt ni trop tard, selon la règle écrite ci-dessus.
        assert mismatches == [], f"{where} : {mismatches}"
        # Fin de partie cohérente : soit un vainqueur, soit la limite de cycles.
        if winner is None:
            assert len(nights) == MAX_CYCLES, where
        else:
            assert state.phase == Phase.TERMINEE and state.winner == winner, where

    # Les deux camps peuvent gagner : une règle cassée qui donne toujours la
    # victoire au même camp serait invisible partie par partie.
    assert stats[Camp.LOUPS] > 0 and stats[Camp.VILLAGEOIS] > 0, stats
