# Lancer depuis la racine du dépôt : python audit/preuves/scripts/cout03_taille_prompt.py  (aucun appel réseau)
"""COUT-03 — Taille des prompts envoyés aux IA (jetons, tokenisation tiktoken o200k_base).

1. Prompt système : le même texte (bloc général + rôle + personnalité) est
   renvoyé à CHAQUE appel ; on mesure sa taille pour chaque rôle et personnalité.
2. Historique : on simule une partie longue (8 jours de débat complets, votes et
   morts annoncés comme par le moteur) et on mesure, jour après jour, la taille
   du message envoyé à un villageois IA pour son premier tour de parole.
   Sans fenêtre d'historique, cette taille croît à chaque jour ; avec une
   fenêtre, elle doit rester stable.
"""
import random
import sys

import tiktoken

from _commun import setup

setup()

from agents.prompts import PERSONALITY_FRAGMENTS, ROLE_FRAGMENTS, assemble_system_prompt  # noqa: E402
from agents.provider import AIActionProvider  # noqa: E402
from engine.context import build_context  # noqa: E402
from engine.models import Phase, Role  # noqa: E402
from engine.roster import new_game  # noqa: E402

enc = tiktoken.get_encoding("o200k_base")


def tokens(text: str) -> int:
    return len(enc.encode(text))


# 1. Prompt système
sizes = [tokens(assemble_system_prompt("Ines", role, slug)) for role in ROLE_FRAGMENTS for slug in PERSONALITY_FRAGMENTS]
print(f"Prompt système : {min(sizes)} à {max(sizes)} jetons (moyenne {sum(sizes) / len(sizes):.0f}), "
      f"sur {len(sizes)} combinaisons rôle × personnalité")

# 2. Historique d'une partie longue
state = new_game("Camille", rng=random.Random(3), human_role=Role.VILLAGEOIS)
ia = {pid: p for pid, p in state.players.items() if not p.is_human}
provider = AIActionProvider(None, {k: p.pseudo for k, p in ia.items()},
                            {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
provider._player_names["human"] = "Camille"
villager = next(p for p in ia.values() if p.role == Role.VILLAGEOIS)
speakers = list(state.players)
rng = random.Random(1)
SENTENCE = "Je trouve que {} reste bien discret depuis hier, et son vote m'a surpris : il faut qu'il s'explique."

print("Taille du message envoyé à un villageois IA, en début de débat :")
for day in range(1, 9):
    # Lever du jour, comme dans GameEngine.run_night_cycle
    if hasattr(state, "day_log_starts"):
        state.day_log_starts.append(len(state.main_room_log))
    state.main_room_log.append({"author": None, "text": "☀️ Le jour se lève, le village se réveille…"})
    state.main_room_log.append({"author": None, "text": "Personne n'est mort cette nuit."})
    state.cycle, state.phase = day, Phase.JOUR_DEBAT
    size = tokens(provider._build_user_content(villager.id, build_context(state, villager, [])))
    print(f"   jour {day} : {size} jetons")
    # Débat complet (2 tours de parole x 6 joueurs) puis votes publics
    for _ in range(2):
        for pid in speakers:
            target = rng.choice([p for p in speakers if p != pid])
            state.main_room_log.append({"author": pid, "text": SENTENCE.format(state.players[target].pseudo)})
    votes = ", ".join(f"{state.players[p].pseudo} → {state.players[rng.choice(speakers)].pseudo}" for p in speakers)
    state.main_room_log.append({"author": None, "text": f"🗳️ Votes : {votes}."})
    state.main_room_log.append({"author": None, "text": "Égalité : personne n'est éliminé aujourd'hui."})

sys.stdout.flush()
