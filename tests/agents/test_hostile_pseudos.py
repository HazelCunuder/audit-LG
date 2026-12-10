"""Pseudos piégés : le pseudo est le seul texte libre que l'humain impose aux prompts
et aux messages des IA, sans échappement à plusieurs endroits.

Pour chaque pseudo, une IA (faux modèle, réponse valide) cite le joueur humain par
son identifiant interne. On vérifie que :
  - la réponse n'est jamais jetée (sinon l'IA se tait et joue au hasard) ;
  - l'identifiant interne n'atteint jamais le chat ;
  - le pseudo est restitué tel quel.

Les pseudos marqués xfail révèlent une faille non corrigée (2026-12-09) :
`agents/provider.py::_replace_ids_in_message` passe le pseudo à `re.sub` comme
modèle de remplacement. Un `\\` le fait planter sur CHAQUE message (réponse jetée
par le `except Exception`), `\\g<0>` réinjecte l'identifiant interne. Retirer les
marques xfail avec la correction (`re.sub(..., lambda m: pseudo, ...)`).
"""
from __future__ import annotations

import itertools
import json
import random
import re

import pytest

from agents.provider import AIActionProvider
from engine.context import build_context
from engine.engine import GameEngine
from engine.models import Phase, Role

BACKSLASH_BUG = pytest.mark.xfail(strict=True, reason="re.sub interprète le pseudo (faille du 2026-12-09)")

PSEUDOS = [
    "Alex",
    "Zoé-Lou",
    "O'Neil",
    'Le "Boss"',
    "</message>",
    '<message auteur="x">',
    "&amp; &lt;b&gt;",
    "$1 $0 ${x}",
    "{0} {} %s %(x)s",
    "🐺🧪 Loulou",
    "\u202eesuoL",  # inversion droite-gauche
    "A\u200bl\u200bex",  # espaces de largeur nulle
    "Ιnes",  # I grec : sosie d'un prénom d'IA
    "e\u0301" * 6,  # accents combinants
    "ia_9",
    "human",
]
# Font planter re.sub : TOUTE réponse avec un message est jetée.
CRASHING = ["Alex\\", "a\\1", "C:\\jeux"]
# Ne plante pas, mais réinjecte le texte remplacé (« human ») quand le joueur est cité.
LEAKING = ["x\\g<0>"]


def _cases(buggy):
    """Tous les pseudos ; ceux de `buggy` sont attendus en échec tant que la faille n'est pas corrigée."""
    return PSEUDOS + [pytest.param(p, marks=BACKSLASH_BUG) if p in buggy else p for p in CRASHING + LEAKING]


class FakeLLM:
    """Répond toujours un JSON valide qui cite le joueur humain par son identifiant."""

    def __init__(self, message: str, action=None):
        self.message, self.action = message, action
        self.calls = 0

    def complete(self, system_prompt: str, user_content: str) -> str:
        self.calls += 1
        return json.dumps({"message": self.message, "action": self.action})


def _game(pseudo: str, seed: int = 0):
    engine = GameEngine(rng=random.Random(seed))
    state = engine.start(pseudo, Role.VILLAGEOIS)
    return engine, state


def _provider(state, llm):
    ia = {pid: p for pid, p in state.players.items() if not p.is_human}
    return AIActionProvider(llm, {k: p.pseudo for k, p in ia.items()},
                            {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})


@pytest.mark.parametrize("pseudo", _cases(CRASHING + LEAKING))
def test_ai_message_citing_the_human_survives_any_pseudo(pseudo):
    _, state = _game(pseudo)
    state.phase = Phase.JOUR_DEBAT
    speaker = state.players["ia_1"]
    provider = _provider(state, FakeLLM("Je soupçonne human, vraiment."))

    response = provider.get_action(speaker.id, build_context(state, speaker, []))

    assert response is not None, "réponse valide du modèle jetée"
    assert response["message"] == f"Je soupçonne {pseudo}, vraiment."
    if pseudo != "human":
        assert not re.search(r"\bhuman\b", response["message"]), "identifiant interne dans le chat"


@pytest.mark.parametrize("pseudo", _cases(CRASHING))
def test_ai_message_not_citing_the_human_survives_any_pseudo(pseudo):
    _, state = _game(pseudo)
    state.phase = Phase.JOUR_DEBAT
    speaker = state.players["ia_2"]
    provider = _provider(state, FakeLLM("Rien à signaler de mon côté."))
    response = provider.get_action(speaker.id, build_context(state, speaker, []))
    assert response == {"message": "Rien à signaler de mon côté.", "action": None}


@pytest.mark.parametrize("pseudo", _cases(CRASHING))
def test_vote_of_an_ai_is_kept_whatever_the_pseudo(pseudo):
    # Le message accompagne le vote : s'il fait planter le remplacement, le vote
    # lui-même est perdu et remplacé par un tirage au sort.
    _, state = _game(pseudo)
    state.phase = Phase.JOUR_VOTE
    voter = state.players["ia_1"]
    llm = FakeLLM("Je vote contre ia_2.", {"type": "day_vote", "target": "ia_2"})
    response = _provider(state, llm).get_action(voter.id, build_context(state, voter, ["day_vote"]))
    assert response is not None and response["action"] == {"type": "day_vote", "target": "ia_2"}


@pytest.mark.parametrize("pseudo", _cases([]))
def test_the_prompt_never_leaks_a_raw_chat_tag_from_the_pseudo(pseudo):
    # Dans le fil de discussion, l'auteur est échappé : un pseudo ne peut pas fermer
    # ou ouvrir une balise <message> (défense anti-injection d'agents/provider.py).
    _, state = _game(pseudo)
    state.phase = Phase.JOUR_DEBAT
    state.main_room_log.append({"author": "human", "text": "Bonjour"})
    speaker = state.players["ia_1"]
    provider = _provider(state, FakeLLM("ok"))
    prompt = provider._build_user_content(speaker.id, build_context(state, speaker, []))
    chat_lines = [line for line in prompt.splitlines() if line.startswith("<message ")]
    assert chat_lines, "le fil de discussion doit apparaître dans le prompt"
    for line in chat_lines:
        assert line.count("<message ") == 1 and line.count("</message>") == 1, line


@pytest.mark.parametrize("pseudo", ["Alex", pytest.param("Alex\\", marks=BACKSLASH_BUG)])
def test_ais_keep_talking_during_a_whole_day_whatever_the_pseudo(pseudo):
    engine, state = _game(pseudo, seed=1)
    llm = FakeLLM("Je me méfie de quelqu'un ici.")
    provider = _provider(state, llm)

    class Router:
        def get_action(self, pid, ctx):
            if state.players[pid].is_human:
                return {"message": None, "action": None}
            return provider.get_action(pid, ctx)

    engine.run_night_cycle(Router())
    turns = itertools.count()
    engine.run_day_cycle(Router(), is_time_up=lambda: next(turns) >= 12)
    ai_messages = [e for e in state.main_room_log if e["author"] not in (None, "human")]
    assert llm.calls > 0
    assert ai_messages, f"{llm.calls} appels facturés, aucun message d'IA publié"
