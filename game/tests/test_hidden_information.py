"""Test différentiel des fuites d'information (généralise FON-01).

Principe : on joue deux fois la même nuit, à un secret près (potions restantes
de la sorcière, nombre de tours de concertation des loups...). Les décisions
visibles sont identiques (même victime, aucune potion utilisée) : rien de ce que
reçoit le navigateur du joueur ne doit donc différer entre les deux versions.

On relève l'état tel que la session l'enverrait au navigateur (`snapshot()`) à
chaque instant où il peut partir : à chaque signal de changement (`_notify`),
au début et à la fin de chaque appel d'IA. Les relevés consécutifs identiques
sont fusionnés, comme le fait la diffusion (QUAL-18). Ce test attrape d'un coup
le compteur d'appels (FON-01), l'indicateur « X réfléchit… », et tout champ
ajouté plus tard à l'état qui dépendrait d'un secret.
"""
import json
import random
import threading
import unittest
from unittest import mock

from django.test import SimpleTestCase, override_settings

from engine.engine import GameEngine
from engine.models import Role
from game.providers import HumanProvider, RouterProvider
from game.session import session


class ScriptedAI:
    """IA déterministe qui déclare chaque appel à la session, comme le vrai client LLM.

    Loups : désaccord pendant `wolf_disagreements` tours, puis accord sur `victim`.
    Sorcière : n'utilise jamais ses potions.
    """

    def __init__(self, state, victim, wolf_disagreements, sample):
        self.state = state
        self.victim = victim
        self.wolf_disagreements = wolf_disagreements
        self.sample = sample
        self.wolf_calls = {}

    def get_action(self, player_id, context):
        self.sample()
        session._record_ai_call(session._gen, "fournisseur/modele", {"total_tokens": 100})
        self.sample()
        if context["phase"] == "nuit_loups":
            n = self.wolf_calls[player_id] = self.wolf_calls.get(player_id, 0) + 1
            target = self.victim
            leader = player_id == min(context["known_wolf_ids"] + [player_id])
            if n <= self.wolf_disagreements and not leader:
                # Le second loup propose quelqu'un d'autre : pas d'accord, nouveau tour.
                target = next(p["id"] for p in context["alive_players"]
                              if p["id"] not in context["known_wolf_ids"] and p["id"] not in (player_id, self.victim))
            return {"message": None, "action": {"type": "night_kill_target", "target": target}}
        return {"message": None, "action": None}  # sorcière : aucune potion


def observed_night(heal_left=True, poison_left=True, wolf_disagreements=0, seed=3):
    """Joue la nuit 2 d'une partie où l'humain est villageois ; renvoie ce qu'a vu son navigateur."""
    session.abandon()
    session.reset()
    engine = GameEngine(rng=random.Random(seed))
    state = engine.start("Humain", Role.VILLAGEOIS)
    state.cycle = 2  # nuit 2 : les loups IA sont consultés, la sorcière IA a droit au poison
    witch = next(p for p in state.players.values() if p.role == Role.SORCIERE)
    assert not witch.is_human
    witch.witch_heal_used, witch.witch_poison_used = not heal_left, not poison_left
    victim = next(p.id for p in state.players.values() if p.role == Role.VILLAGEOIS and not p.is_human)

    session.engine = engine
    session.human = HumanProvider(5)
    session.running = True

    seen = []

    def sample():
        payload = json.dumps(session.snapshot(), sort_keys=True)
        if not seen or seen[-1] != payload:
            seen.append(payload)

    gen = session._gen
    router = RouterProvider(engine, ScriptedAI(state, victim, wolf_disagreements, sample), session.human,
                            threading.Event(), on_thinking=lambda name: session._set_thinking(gen, name),
                            on_turn=session._notify)
    with mock.patch.object(session, "_notify", side_effect=sample):
        sample()
        engine.run_night_cycle(router)
        sample()  # aube : morts de la nuit annoncés
    session.running = False
    return [json.loads(s) for s in seen]


@override_settings(FAKE_AI=True, FAKE_AI_DELAY_S=0, PHASE_PAUSE_S=0)
class HiddenInformationTests(SimpleTestCase):
    def tearDown(self):
        session.abandon()

    def assertSameView(self, a, b, secret):
        if a != b:
            pairs = zip(a + [None] * len(b), b + [None] * len(a), strict=True)
            i, x, y = next((i, x, y) for i, (x, y) in enumerate(pairs) if x != y)
            changed = sorted(k for k in set(x or {}) | set(y or {}) if (x or {}).get(k) != (y or {}).get(k))
            self.fail(f"{secret} : le navigateur voit une différence au relevé {i} "
                      f"({len(a)} relevés contre {len(b)}), champs : {changed}")

    def test_the_scenario_really_differs_in_ai_calls(self):
        # Garde-fou du test lui-même : les variantes font bien un nombre d'appels différent.
        def calls(**kw):
            observed_night(**kw)
            return session.ai_stats["calls"]
        self.assertNotEqual(calls(), calls(heal_left=False))
        self.assertNotEqual(calls(), calls(wolf_disagreements=2))

    def test_witch_potions_left_are_invisible(self):
        both = observed_night()
        for kw in (dict(heal_left=False), dict(poison_left=False)):
            self.assertSameView(both, observed_night(**kw), f"potions restantes {kw}")

    def test_wolf_negotiation_length_is_invisible_to_a_villager(self):
        self.assertSameView(observed_night(), observed_night(wolf_disagreements=2), "tours de concertation des loups")

    def test_the_dawn_announcement_does_not_depend_on_secrets(self):
        dawn = [observed_night(**kw)[-1] for kw in (dict(), dict(heal_left=False), dict(wolf_disagreements=2))]
        self.assertEqual(dawn[0], dawn[1])
        self.assertEqual(dawn[0], dawn[2])

    @unittest.expectedFailure
    def test_a_witch_without_any_potion_is_invisible(self):
        # FAILLE NON CORRIGÉE (trouvée par ce test, 2026-12-09) : sans aucune potion,
        # la sorcière n'est pas appelée, et la phase « Nuit — la sorcière » ne dure
        # qu'un instant ; avec une potion, elle dure le temps d'un appel d'IA (plusieurs
        # secondes). Le joueur déduit qu'elle n'a plus rien. Retirer le décorateur
        # avec la correction (par exemple une durée minimale fixe pour chaque phase de nuit).
        self.assertSameView(observed_night(), observed_night(heal_left=False, poison_left=False), "aucune potion")
