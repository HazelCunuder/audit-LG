"""FON-03 — Le compteur d'appels IA affiché au joueur (badge « modèle · jetons »)
avance pendant la nuit et révèle ce qui s'y passe.

game/session.py:234-238 publie le compteur en temps réel, nuit comprise. Un
joueur loup observe combien d'appels ont lieu pendant « Nuit — la sorcière » :
2 = sorcière IA vivante avec ses deux potions, 1 = une seule potion restante,
0 = plus aucune potion. Régression : le commit b855ca9 avait corrigé cette fuite,
le commit a14db81 l'a réintroduite.
"""
import random

from _bootstrap import setup, verdict

setup()

from engine.engine import GameEngine  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from game.providers import FakeAIProvider  # noqa: E402
from game.session import session  # noqa: E402

for seed in range(50):
    session.reset()
    engine = GameEngine(rng=random.Random(seed))
    state = engine.start("Loup humain", Role.LOUP)
    session.engine = engine
    witch = next(p for p in state.players.values() if p.role == Role.SORCIERE)
    fake = FakeAIProvider(rng=random.Random(seed), delay_s=0)
    seen = []  # (nuit, phase, compteur affiché au joueur)

    class Provider:
        def get_action(self, pid, ctx):
            if state.players[pid].is_human:
                others = [p["id"] for p in ctx["alive_players"]
                          if p["id"] != pid and state.players[p["id"]].role != Role.LOUP]
                if ctx["phase"] == "nuit_loups":
                    target = witch.id if state.cycle == 2 and witch.alive else others[0]
                    return {"message": None, "action": {"type": "night_kill_target", "target": target}}
                if "day_vote" in ctx["legal_action_types"]:
                    return {"message": None, "action": {"type": "day_vote", "target": others[0]}}
                return {"message": None, "action": None}
            session._record_ai_call(session._gen, "groq/modele", {"total_tokens": 1000})
            seen.append((state.cycle, ctx["phase"], session.snapshot()["ai_stats"]["calls"]))
            return fake.get_action(pid, ctx)

    p = Provider()
    for _ in range(2):
        if engine.check_and_set_winner():
            break
        engine.run_night_cycle(p)
        if engine.check_and_set_winner():
            break
        engine.run_day_cycle(p, is_time_up=lambda: True)
        state.cycle += 1
    witch_calls = {c: sum(1 for n, ph, _ in seen if n == c and ph == Phase.NUIT_SORCIERE.value) for c in (1, 2)}
    if witch_calls[2]:
        print(f"Graine {seed} : sorcière = {witch.pseudo} (IA)")
        for night in (1, 2):
            print(f"   nuit {night} : le compteur affiché au loup humain avance de {witch_calls[night]} "
                  f"pendant « Nuit — la sorcière »")
        print(f"   état réel : soin utilisé={witch.witch_heal_used}, poison utilisé={witch.witch_poison_used}")
        verdict(True, "le loup humain déduit l'existence et l'usage des potions de la sorcière IA")
        break
