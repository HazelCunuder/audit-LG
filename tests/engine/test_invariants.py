"""Invariants du moteur vérifiés sur de nombreuses parties aléatoires (QUAL-03).

Les autres tests du moteur vérifient des situations choisies à la main. Ici, on
joue des centaines de parties complètes avec des joueurs « chaotiques » : ils
répondent parfois correctement, parfois avec une cible morte, inexistante ou
eux-mêmes, un mauvais type d'action, du contenu mal formé, ou rien du tout.
Après chaque nuit et chaque jour, on vérifie les règles qui doivent TOUJOURS
tenir. En cas d'échec, le message donne la graine : relancer
`play_checked_game(<graine>)` rejoue exactement la même partie.
"""

from __future__ import annotations

import random

import pytest

from engine.engine import GameEngine
from engine.models import Camp, Phase, Role

GAMES = 300
MAX_CYCLES = 10  # comme la boucle de production (game/session.py)
DEBATE_TURNS = 12  # tours de parole par jour (remplace l'horloge, pour aller vite)
HUMAN_ROLES = [None, Role.LOUP, Role.SORCIERE, Role.VILLAGEOIS]


class ChaoticPlayers:
    """Répond à la place de tous les joueurs (humain compris), de façon aléatoire,
    et vérifie au passage ce que le moteur leur montre."""

    def __init__(self, engine: GameEngine, rng: random.Random):
        self.engine = engine
        self.rng = rng
        self.calls = 0

    def _target(self, context: dict, player_id: str) -> str | None:
        alive = [p["id"] for p in context["alive_players"]]
        dead = [p["id"] for p in context["dead_players"]]
        return self.rng.choice(
            alive * 4                      # le plus souvent, une cible vivante (parfois soi-même)
            + dead                         # un mort
            + [player_id, "ia_99", "", None]  # soi-même, inexistant, vide, absent
        )

    def get_action(self, player_id: str, context: dict) -> dict | None:
        self.calls += 1
        state = self.engine.state
        player = state.get(player_id)

        # --- ce que le moteur montre au joueur -----------------------------
        assert player.alive, f"le mort {player_id} est consulté ({context['phase']})"
        if player.role != Role.LOUP:
            assert context["wolf_room_log"] is None, f"{player_id} (non-loup) voit le salon des loups"
            assert context["known_wolf_ids"] == [], f"{player_id} (non-loup) connaît les loups"
        if "wolf_target_tonight" in context:
            assert player.role == Role.SORCIERE, f"{player_id} (non-sorcière) connaît la cible des loups"
        assert all(a["type"].startswith("witch_") for a in context["my_night_actions"])
        if player.role != Role.SORCIERE:
            assert context["my_night_actions"] == [], f"{player_id} voit des actions de nuit"

        # --- réponse aléatoire, valide ou non --------------------------------
        roll = self.rng.random()
        if roll < 0.1:
            return None
        if roll < 0.15:
            return {"garbage": True}
        legal = context["legal_action_types"]
        action_type = self.rng.choice(legal + ["day_vote", "witch_heal"]) if legal else None
        action = None
        if action_type is not None and self.rng.random() < 0.85:
            target = context.get("wolf_target_tonight") if action_type == "witch_heal" else None
            action = {"type": action_type, "target": target or self._target(context, player_id)}
        message = self.rng.choice([None, "Je me méfie de quelqu'un.", "", "Je passe."])
        return {"message": message, "action": action}


def _alive(state) -> set[str]:
    return {pid for pid, p in state.players.items() if p.alive}


def _check_end(state, winner) -> None:
    wolves = [p for p in state.players.values() if p.alive and p.role == Role.LOUP]
    others = [p for p in state.players.values() if p.alive and p.role != Role.LOUP]
    assert state.phase == Phase.TERMINEE
    if winner == Camp.VILLAGEOIS:
        assert not wolves, "victoire du village avec un loup vivant"
    else:
        assert len(wolves) > len(others), "victoire des loups sans supériorité numérique"


def play_checked_game(seed: int) -> Camp:
    """Joue une partie complète en vérifiant les invariants ; retourne le vainqueur."""
    rng = random.Random(seed)
    engine = GameEngine(debate_duration_s=0, rng=random.Random(seed + 10_000))
    state = engine.start("Camille", human_role=HUMAN_ROLES[seed % len(HUMAN_ROLES)])
    players = ChaoticPlayers(engine, rng)

    # Distribution : 6 joueurs, 2 loups, 1 sorcière, 3 villageois, un seul humain.
    roles = sorted(p.role.value for p in state.players.values())
    assert roles == ["loup", "loup", "sorciere", "villageois", "villageois", "villageois"]
    assert sum(p.is_human for p in state.players.values()) == 1

    heal_uses = poison_uses = 0
    winner = engine.check_and_set_winner()
    assert winner is None, "partie gagnée avant d'avoir commencé"

    for _ in range(MAX_CYCLES):
        # --- nuit -------------------------------------------------------------
        before = _alive(state)
        witch = next(p for p in state.players.values() if p.role == Role.SORCIERE)
        heal_before, poison_before = witch.witch_heal_used, witch.witch_poison_used

        dead = engine.run_night_cycle(players)

        assert len(dead) <= 2, f"{len(dead)} morts en une nuit"
        assert len(dead) == len(set(dead))
        assert set(dead) <= before, "un joueur déjà mort meurt une deuxième fois"
        assert _alive(state) == before - set(dead), "les morts annoncés ne sont pas ceux de l'état"
        assert state.last_wolf_target in before
        assert state.players[state.last_wolf_target].role != Role.LOUP, "les loups ont visé un loup"
        # Potions : une fois utilisée, une potion reste utilisée et ne sert plus.
        assert not (heal_before and not witch.witch_heal_used)
        assert not (poison_before and not witch.witch_poison_used)
        heal_uses += witch.witch_heal_used and not heal_before
        poison_uses += witch.witch_poison_used and not poison_before
        assert heal_uses <= 1 and poison_uses <= 1, "une potion a servi deux fois"
        tonight = [a for a in state.night_actions.get(witch.id, []) if a["cycle"] == state.cycle]
        poisoned = next((a["target"] for a in tonight if a["type"] == "witch_poison"), None)
        if poisoned is not None:
            assert poisoned != witch.id, "la sorcière s'est empoisonnée"
            assert poisoned in dead, "la victime du poison a survécu"
        if witch.witch_heal_used and not heal_before:
            assert state.last_wolf_target != witch.id, "la sorcière s'est soignée elle-même"
            # Les deux potions s'appliquent indépendamment (spec, cas limites) : soigner puis
            # empoisonner la même personne la tue. Sinon, la personne soignée survit.
            if poisoned != state.last_wolf_target:
                assert state.last_wolf_target not in dead, "soin utilisé, victime morte quand même"
        elif not tonight:
            assert state.last_wolf_target in dead, "victime des loups vivante sans soin"

        winner = engine.check_and_set_winner()
        if winner is not None:
            break

        # --- jour -------------------------------------------------------------
        before = _alive(state)
        log_size = len(state.main_room_log)
        turns = iter(range(DEBATE_TURNS + 1))
        eliminated, fallback_used = engine.run_day_cycle(players, is_time_up=lambda t=turns: next(t) >= DEBATE_TURNS)

        after = _alive(state)
        assert after <= before, "un mort est revenu à la vie"
        assert len(before - after) <= 1, "plus d'un éliminé en une journée"
        assert (before - after) == ({eliminated} if eliminated else set())
        assert set(fallback_used) <= before
        # Le dépouillement publié : chaque vivant vote une fois, jamais contre lui-même.
        ballots_lines = [e["text"] for e in state.main_room_log[log_size:] if e["text"].startswith("🗳️ Votes")]
        if len(before) == 2:
            # À deux, pas de vote : il finirait forcément à égalité (FON-10).
            assert ballots_lines == [] and eliminated is None and fallback_used == []
        else:
            assert len(ballots_lines) == 1, "le vote du jour n'a pas été publié une fois exactement"
            _check_ballots(ballots_lines[0], state, before)

        winner = engine.check_and_set_winner()
        if winner is not None:
            break
        state.cycle += 1

    assert winner is not None, f"pas de vainqueur après {MAX_CYCLES} manches"
    _check_end(state, winner)
    return winner


def _check_ballots(ballots_line: str, state, before: set[str]) -> None:
    pseudo_to_id = {p.pseudo: pid for pid, p in state.players.items()}
    # Les votes attribués d'office sont marqués « (vote par défaut) » (IA-01).
    ballots = [b.replace(" (vote par défaut)", "").split(" → ")
               for b in ballots_line.removeprefix("🗳️ Votes : ").removesuffix(".").split(", ")]
    voters = [pseudo_to_id[v] for v, _ in ballots]
    assert sorted(voters) == sorted(before), "tous les vivants n'ont pas voté exactement une fois"
    for voter, target in ballots:
        assert voter != target, f"{voter} a voté contre lui-même"
        assert pseudo_to_id[target] in before, f"vote pour {target}, qui n'est pas vivant"


@pytest.mark.parametrize("seed", range(GAMES))
def test_invariants_hold_for_a_random_game(seed):
    try:
        play_checked_game(seed)
    except AssertionError as exc:
        raise AssertionError(f"graine {seed} : {exc}") from exc


def test_both_camps_can_win():
    """Contrôle du test lui-même : les parties aléatoires couvrent les deux issues."""
    winners = {play_checked_game(seed) for seed in range(60)}
    assert winners == {Camp.LOUPS, Camp.VILLAGEOIS}
