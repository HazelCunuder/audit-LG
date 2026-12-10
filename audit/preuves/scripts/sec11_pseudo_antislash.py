"""SEC-11 — Un pseudo contenant « \\ » rend les cinq IA muettes et les fait jouer au hasard.

agents/provider.py::_replace_ids_in_message remplace les identifiants internes
par les pseudos avec `re.sub(motif, pseudo, message)` : le pseudo est interprété
comme un MODÈLE de remplacement. Un « \\ » final, ou « \\1 », lève une erreur
sur chaque message d'IA, même s'il ne cite pas le joueur ; le
`except Exception: return None` de get_action jette alors toute la réponse,
action comprise. Le pseudo « x\\g<0> » réinjecte l'identifiant interne « human ».

On joue une nuit et un jour avec le vrai AIActionProvider et un faux modèle qui
répond toujours un JSON valide (aucun appel réseau).

Depuis SEC-04, l'accueil refuse ces pseudos : le verdict porte sur le défaut qui
reste dans agents/provider.py, pas sur ce qu'un joueur peut saisir.
"""
import itertools
import json
import random

from _commun import setup, verdict

setup()

from agents.provider import AIActionProvider  # noqa: E402
from engine.context import build_context  # noqa: E402
from engine.engine import GameEngine  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from game.views import pseudo_error  # noqa: E402
from agents.moderation import is_blocked  # noqa: E402


class FakeLLM:
    def __init__(self, message):
        self.message, self.calls = message, 0

    def complete(self, system_prompt, user_content):
        self.calls += 1
        return json.dumps({"message": self.message, "action": None})


def provider_for(state, llm):
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    return AIActionProvider(llm, {k: p.pseudo for k, p in ia.items()},
                            {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})


def play_night_and_day(pseudo):
    engine = GameEngine(rng=random.Random(1))
    state = engine.start(pseudo, Role.VILLAGEOIS)
    llm = FakeLLM("Je me méfie de quelqu'un ici.")
    ai = provider_for(state, llm)
    discarded = 0

    class Router:
        def get_action(self, pid, ctx):
            nonlocal discarded
            if state.players[pid].is_human:
                return {"message": None, "action": None}
            response = ai.get_action(pid, ctx)
            discarded += response is None
            return response

    engine.run_night_cycle(Router())
    turns = itertools.count()
    engine.run_day_cycle(Router(), is_time_up=lambda: next(turns) >= 12)
    published = sum(1 for e in state.main_room_log if e["author"] not in (None, "human"))
    return llm.calls, discarded, published


for pseudo in ("Alex", "Alex\\"):
    accepted = pseudo_error(pseudo) is None and not is_blocked(pseudo)
    calls, discarded, published = play_night_and_day(pseudo)
    print(f"pseudo {pseudo!r} (accepté à l'accueil : {accepted}) : {calls} appels facturés, "
          f"{discarded} réponses valides jetées, {published} messages d'IA publiés")
    if pseudo != "Alex":
        verdict(calls > 0 and discarded == calls and published == 0,
                "avec ce pseudo, toutes les réponses des IA sont jetées : aucune IA ne parle, "
                "votes et actions de nuit tirés au sort, appels quand même facturés")

engine = GameEngine(rng=random.Random(0))
state = engine.start("x\\g<0>", Role.VILLAGEOIS)
state.phase = Phase.JOUR_DEBAT
speaker = state.players["ia_1"]
response = provider_for(state, FakeLLM("Je soupçonne human.")).get_action(speaker.id, build_context(state, speaker, []))
print(f"\npseudo 'x\\g<0>' : message affiché « {response['message']} »")
verdict("human" in response["message"], "l'identifiant interne « human » atteint le chat")
