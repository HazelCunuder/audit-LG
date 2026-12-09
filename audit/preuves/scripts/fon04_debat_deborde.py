"""FON-04 — Le débat dépasse la durée annoncée.

engine/day.py ne vérifie is_time_up() qu'AVANT chaque tour de parole : un tour
humain commencé avant la fin du débat dure tout le délai humain (HUMAN_TIMEOUT_S),
même si le débat devait se terminer bien avant. Le minuteur affiche alors 0:00
alors que le débat continue.

Mesure sur la vraie boucle de jeu (game/session.py, IA scriptée) : débat annoncé
de 3 s, délai humain de 15 s, joueur humain (villageois) qui ne répond jamais.
Sont mesurés :
- la durée réelle de la phase « Jour — débat » ;
- l'heure de fin du compte à rebours affiché au joueur (pending["deadline"])
  par rapport à la fin annoncée du débat (debate_deadline).
"""
import time

from _commun import setup, verdict

DEBATE_S, HUMAN_S = 3, 15
setup(DEBATE_DURATION_S=DEBATE_S, HUMAN_TIMEOUT_S=HUMAN_S, FAKE_AI_DELAY_S=0.02, PHASE_PAUSE_S=0,
      IDLE_ABANDON_S=600)

from engine.models import Phase, Role  # noqa: E402
from game.session import session  # noqa: E402

MARGIN_S = 1.0  # tolérance (pauses, IA scriptée) avant de parler de débordement


def wait(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def phase():
    return session.engine.state.phase if session.engine and session.engine.state else None


result = None
for attempt in range(10):  # l'humain doit être vivant au débat (il peut être dévoré la 1re nuit)
    session.start("preuve-fon04", "Testeur", Role.VILLAGEOIS)
    session.client_connected()  # un onglet ouvert : pas d'abandon automatique pendant la mesure
    if not wait(lambda: phase() == Phase.JOUR_DEBAT, 10):
        session.abandon()
        continue
    t_start = time.time()
    announced_end = session.debate_deadline
    if not session.engine.state.players["human"].alive:
        session.abandon()
        continue
    shown_end = None
    while phase() == Phase.JOUR_DEBAT:
        pending = session.human.pending if session.human else None
        if pending:
            shown_end = max(shown_end or 0, pending["deadline"])
        time.sleep(0.01)
    t_end = time.time()
    result = (t_end - t_start, t_end - announced_end, shown_end - announced_end if shown_end else None)
    session.abandon()
    break

if result is None:
    print("Mesure impossible : humain dévoré à chaque tirage")
else:
    duration, overflow, shown_overflow = result
    print(f"Débat annoncé : {DEBATE_S} s ; délai d'un tour humain : {HUMAN_S} s ; le joueur ne répond pas")
    print(f"   durée réelle du débat : {duration:.1f} s (fin {overflow:+.1f} s par rapport à la fin annoncée)")
    if shown_overflow is not None:
        print(f"   compte à rebours affiché au joueur : se termine {shown_overflow:+.1f} s après la fin annoncée")
    verdict(overflow > MARGIN_S, f"le débat dépasse la durée annoncée de {overflow:.1f} s")
