# Lancer depuis la racine du dépôt : python audit/preuves/scripts/fon10_regles_victoire.py  (FON-10, RGPD-04)
import os, sys, random, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _commun import setup  # réglages de test, clé jetable (obligatoire depuis SEC-03)
setup(FAKE_AI_DELAY_S="0.01", PHASE_PAUSE_S="0.01")
from engine.roster import new_game
from engine.models import Role, Camp
from engine import night, victory
from engine.actions import validate_action, ActionInvalid
from engine.models import ActionType

# 1. Dernier loup tue la dernière villageoise pendant qu'elle l'empoisonne : tout le monde meurt.
st = new_game("Camille", rng=random.Random(1))
for p in st.players.values(): p.alive = False
w = next(p for p in st.players.values() if p.role == Role.LOUP); s = next(p for p in st.players.values() if p.role == Role.SORCIERE)
w.alive = s.alive = True
night.apply_night_deaths(st, s.id, healed=False, poisoned_id=w.id)
print("[REGLE] tous morts -> vainqueur annoncé :", victory.check_victory(st))

# 2. 1 loup contre 1 villageois : la partie continue (supériorité stricte)
st = new_game("Camille", rng=random.Random(1))
v = next(p for p in st.players.values() if p.role == Role.VILLAGEOIS)
for p in st.players.values(): p.alive = p in (w, v) or p.id in (w.id, v.id)
print("[REGLE] 1 loup vs 1 villageois ->", victory.check_victory(st))

# 3. Sorcière : soin + poison sur la même cible la même nuit
st = new_game("Camille", rng=random.Random(1)); s = next(p for p in st.players.values() if p.role == Role.SORCIERE)
vic = next(p for p in st.players.values() if p.role == Role.VILLAGEOIS); st.last_wolf_target = vic.id
for t in (ActionType.WITCH_HEAL, ActionType.WITCH_POISON):
    try: validate_action(st, s.id, t, vic.id); print(f"[REGLE] {t.value} sur la victime des loups -> accepté")
    except ActionInvalid as e: print(f"[REGLE] {t.value} -> refusé ({e})")

# 4. Conservation : après abandon, pseudo et messages restent en mémoire
from game.session import session
session.start("k", "Camille Martin", Role.VILLAGEOIS); time.sleep(0.3)
session.engine.state.main_room_log.append({"author": "human", "text": "J'habite 12 rue des Lilas"})
session.abandon(); time.sleep(0.3)
st = session.engine.state
print("[RGPD] après abandon, encore en mémoire :", st.players["human"].pseudo, "|", [e["text"] for e in st.main_room_log if e["author"] == "human"])
# 5. Humain loup mort : voit-il toujours l'antre ?
session.start("k", "Camille", Role.LOUP); time.sleep(0.3)
session.engine.state.players["human"].alive = False
snap = session.snapshot(); print("[FRONT] humain loup mort voit l'antre :", snap["wolf_log"] is not None, "| rôles vivants visibles :", [p["role"] for p in snap["players"] if p["alive"]])
session.abandon()
