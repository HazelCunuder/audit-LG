"""QUAL-18 — Diffusion par sondage toutes les 250 ms.

game/session.py::_watch reconstruit et sérialise l'état complet de la partie
toutes les 250 ms, même quand rien ne change, pour le comparer au précédent.

Mesures sur la vraie boucle de jeu (IA scriptée), avec une boucle asyncio et la
couche de canaux en mémoire comme en production :
1. Partie en attente du joueur (rien ne change pendant 3 s) : nombre de
   reconstructions de l'état complet (session.snapshot) par seconde.
2. Partie jouée jusqu'au bout : nombre total de reconstructions, et délai entre
   l'ajout d'un message au fil principal et son premier envoi aux clients
   (moyenne et maximum), pour vérifier que l'affichage reste réactif.
"""
import asyncio
import statistics
import threading
import time

from _commun import setup, verdict

setup(FAKE_AI_DELAY_S=0.05, PHASE_PAUSE_S=0.2, HUMAN_TIMEOUT_S=3, DEBATE_DURATION_S=2, IDLE_ABANDON_S=600)

from channels.layers import get_channel_layer  # noqa: E402

from engine.models import Phase, Role  # noqa: E402
from game.session import session  # noqa: E402

# Boucle asyncio des « consumers », comme sous Daphne.
loop = asyncio.new_event_loop()
threading.Thread(target=loop.run_forever, daemon=True).start()
session.loop = loop

# Compte les reconstructions de l'état complet.
rebuilds = {"n": 0}
original_snapshot = type(session).snapshot


def counting_snapshot(self):
    rebuilds["n"] += 1
    return original_snapshot(self)


type(session).snapshot = counting_snapshot

# Enregistre l'heure du premier envoi de chaque message du fil principal.
first_sent = {}
layer = get_channel_layer()
original_group_send = layer.group_send


async def recording_group_send(group, message):
    if message.get("type") == "game.state":
        now = time.monotonic()
        for i, _ in enumerate(message["payload"].get("main_log") or []):
            first_sent.setdefault(i, now)
    return await original_group_send(group, message)


layer.group_send = recording_group_send


class TimedLog(list):
    """Fil principal qui note l'heure d'ajout de chaque message."""

    def __init__(self, items):
        super().__init__(items)
        self.added = {i: time.monotonic() for i in range(len(items))}

    def append(self, item):
        self.added[len(self)] = time.monotonic()
        super().append(item)


def wait(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


# 1. Partie qui attend le joueur : le loup humain est sollicité dès la 1re nuit.
session.start("preuve-qual18", "Testeur", Role.LOUP)
session.client_connected()
wait(lambda: session.human and session.human.pending, 5)
time.sleep(0.5)  # laisse passer la publication de la demande
before, t0 = rebuilds["n"], time.monotonic()
time.sleep(3)
idle_rate = (rebuilds["n"] - before) / (time.monotonic() - t0)
pending_still = bool(session.human and session.human.pending)
session.abandon()
print(f"1. Partie en attente du joueur pendant 3 s (demande toujours en attente : {pending_still})")
print(f"   reconstructions de l'état complet : {idle_rate:.1f} par seconde, sans aucun changement")
verdict(idle_rate > 1.5, f"l'état complet est reconstruit {idle_rate:.1f} fois par seconde alors que rien ne change")

# 2. Partie complète, joueur villageois qui ne répond pas.
for _ in range(10):
    first_sent.clear()
    rebuilds["n"] = 0
    session.start("preuve-qual18", "Testeur", Role.VILLAGEOIS)
    session.engine.state.main_room_log = TimedLog(session.engine.state.main_room_log)
    session.client_connected()
    t0 = time.monotonic()
    wait(lambda: not session.running, 120)
    duration = time.monotonic() - t0
    state = session.engine.state if session.engine else None
    if state is not None and state.phase == Phase.TERMINEE and isinstance(state.main_room_log, TimedLog):
        break
time.sleep(0.5)
log = state.main_room_log
delays = [first_sent[i] - log.added[i] for i in log.added if i in first_sent]
missing = [i for i in log.added if i not in first_sent]
print(f"2. Partie complète ({duration:.1f} s, {len(log)} messages dans le fil principal)")
print(f"   reconstructions de l'état complet : {rebuilds['n']} ({rebuilds['n'] / duration:.1f} par seconde)")
print(f"   délai entre l'ajout d'un message et son envoi : moyenne {statistics.mean(delays) * 1000:.0f} ms, "
      f"maximum {max(delays) * 1000:.0f} ms, messages jamais envoyés : {len(missing)}")
session.abandon()
