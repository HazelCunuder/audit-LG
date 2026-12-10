"""Fuite par la durée de la phase « Nuit — la sorcière » (ce que voit un joueur villageois)."""
import os, sys, time
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings_test", FAKE_AI="1", FAKE_AI_DELAY_S="0.6",
                  PHASE_PAUSE_S="0.3", HUMAN_TIMEOUT_S="1", IDLE_ABANDON_S="600", DEBATE_DURATION_S="5")
sys.path.insert(0, os.getcwd())
import django; django.setup()
from engine.models import Role
from game.session import GameSession

def run(kill_witch: bool) -> float:
    s = GameSession()
    s.start("owner", "Joueur", Role.VILLAGEOIS)
    if kill_witch:
        w = next(p for p in s.engine.state.players.values() if p.role == Role.SORCIERE); w.witch_heal_used = w.witch_poison_used = True
    seen, t0, total = None, None, 0.0
    deadline = time.time() + 15
    while time.time() < deadline:
        snap = s.snapshot()
        phase = snap.get("phase")
        if phase == "nuit_sorciere" and seen != phase:
            t0 = time.time()
        if t0 is not None and any("Le jour se lève" in (e["text"] or "") for e in snap.get("main_log", [])):
            total += time.time() - t0
            break
        seen = phase
        time.sleep(0.01)
    s.abandon()
    return total

for kill in (False, True):
    d = run(kill)
    print(f"sorcière IA vivante, {'potions déjà utilisées' if kill else 'potion de vie disponible'} : délai entre l'affichage « Nuit — la sorcière » et « Le jour se lève » : {d:.2f} s (nuit 1)")
