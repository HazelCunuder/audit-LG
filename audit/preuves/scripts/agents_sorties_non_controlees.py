"""COUT-02 / FON-02 / FON-03 / FON-05 / IA-01 — Les réponses des agents ne sont validées que sur
leur forme JSON et leur action ; le TEXTE publié n'est jamais contrôlé.

1. Un loup IA reçoit le salon privé des loups pendant le débat public
   (engine/context.py:44) ; s'il en recopie le contenu, rien ne l'arrête.
2. Le message d'une IA n'a aucune limite de taille (l'humain : 500 caractères).
3. Le parseur rejette toute réponse entourée d'un bloc ```json ou précédée d'un
   raisonnement <think> : appel payé, tour perdu (et doublé pour le vote).
"""
import json
import random

from _commun import setup, verdict

setup()

from agents.provider import AIActionProvider  # noqa: E402
from agents.schema import ResponseParseError, parse_response  # noqa: E402
from engine import day  # noqa: E402
from engine.context import build_context  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from engine.roster import new_game  # noqa: E402

state = new_game("Camille", rng=random.Random(1), human_role=Role.VILLAGEOIS)
wolves = state.wolves()
state.wolf_room_log.append({"author": wolves[0].id, "text": f"On mange Camille cette nuit, {wolves[1].pseudo} ?"})
state.phase = Phase.JOUR_DEBAT
ctx = build_context(state, wolves[0], [])
verdict(ctx["wolf_room_log"] is not None, "pendant le débat public, le contexte d'un loup IA contient le salon des loups")

leak = f"Cette nuit dans l'antre, {wolves[1].pseudo} et moi avons choisi notre victime."
huge = "Bla " * 2500


class ScriptedLLM:
    """Simule deux sorties plausibles d'un modèle : une fuite, puis une logorrhée."""
    n = 0

    def complete(self, system_prompt, user_content):
        self.n += 1
        return json.dumps({"message": leak if self.n == 1 else huge, "action": None})


ia = {pid: p for pid, p in state.players.items() if not p.is_human}
ai = AIActionProvider(ScriptedLLM(), {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()},
                      {k: p.personality for k, p in ia.items()})


class OnlyFirstWolf:
    turns = 0

    def get_action(self, pid, context):
        if pid != wolves[0].id:
            return None
        self.turns += 1
        return ai.get_action(pid, context) if self.turns <= 2 else None


day.run_debate_round_robin(state, OnlyFirstWolf(), is_time_up=lambda: False)
public = [e["text"] for e in state.main_room_log if e["author"] == wolves[0].id]
verdict(any("antre" in t for t in public), f"publié tel quel dans le salon public : « {public[0][:90]} »")
verdict(any(len(t) > 500 for t in public), f"message IA publié sans limite : {max(map(len, public))} caractères (humain : 500)")

ok = '{"message": "Je vote Sarah.", "action": {"type": "day_vote", "target": "ia_2"}}'
for label, raw in (("bloc ```json", f"```json\n{ok}\n```"), ("raisonnement <think>", f"<think>Sarah est suspecte.</think>\n{ok}"),
                   ("phrase d'introduction", f"Voici ma réponse : {ok}")):
    try:
        parse_response(raw)
        verdict(False, f"{label} accepté")
    except ResponseParseError:
        verdict(True, f"réponse valide mais {label} -> rejetée en bloc (appel payé pour rien)")

# FON-03 : une cible invalide (pseudo au lieu de l'identifiant) n'a pas de seconde
# chance : request_with_retry ne relance que si la réponse est None.
from engine.day import collect_votes  # noqa: E402

state2 = new_game("Camille", rng=random.Random(2), human_role=Role.VILLAGEOIS)
state2.phase = Phase.JOUR_VOTE
asked = {}


class PseudoInsteadOfId:
    def get_action(self, pid, context):
        asked[pid] = asked.get(pid, 0) + 1
        return {"message": None, "action": {"type": "day_vote", "target": "Sarah"}}


votes, fallback = collect_votes(state2, PseudoInsteadOfId(), rng=random.Random(0))
verdict(all(n == 1 for n in asked.values()) and len(fallback) == len(votes),
        f"cible « Sarah » au lieu de « ia_N » : 1 seul essai par joueur, {len(fallback)}/{len(votes)} votes tirés au sort")
# IA-01 : annonce réellement publiée par le moteur pour ce même scénario.
from engine.engine import GameEngine  # noqa: E402

state3 = new_game("Camille", rng=random.Random(2), human_role=Role.VILLAGEOIS)
moteur = GameEngine(rng=random.Random(0))
moteur.state = state3
moteur.run_day_cycle(PseudoInsteadOfId(), is_time_up=lambda: True)
announce = next(e["text"] for e in state3.main_room_log if e["text"].startswith("🗳️"))
marques = announce.count("(vote par défaut)")
print(f"   [IA-01] annonce publiée par le moteur ({marques}/{len(votes)} votes signalés comme tirés au sort) : « {announce} »")
