# Lancer depuis la racine du dépôt : python audit/preuves/scripts/fon09_regles_revelation.py  (aucun appel réseau)
"""FON-09 — Règles contradictoires entre rôle et personnalité sur la révélation du rôle.

Rôle et personnalité sont tirés indépendamment. Pour chacune des 15
combinaisons, on assemble le prompt système réel et on cherche, phrase par
phrase :
- une permission de révéler son rôle qui s'applique à ce joueur (« tu peux
  révéler ton rôle réel… », « … sauf si c'est stratégique ») ;
- une interdiction absolue (« ne révèle jamais que tu es loup », « tu ne
  révèles jamais ton rôle réel »).
Les deux dans le même prompt, sans règle qui les départage : contradiction.

Après correction, la règle distingue l'aveu (interdit à tous) du bluff (annoncer
un rôle, même le vrai, par calcul : permis à tous). Un bluff n'est pas une
permission de révéler, et l'interdiction d'avouer sous la colère des
personnalités impulsives ne le contredit pas.
"""
import re

from _commun import setup, verdict

setup()

from agents.prompts import PERSONALITY_FRAGMENTS, ROLE_FRAGMENTS, assemble_system_prompt  # noqa: E402
from engine.models import Role  # noqa: E402


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def allows(sentence: str, role: Role) -> bool:
    if "révéler ton rôle" not in sentence or not ("peux" in sentence or "sauf si" in sentence):
        return False
    # Une permission qui exclut explicitement les loups ne s'applique pas à un loup.
    return not (role == Role.LOUP and "sauf si tu es loup" in sentence)


def forbids(sentence: str, role: Role) -> bool:
    if "jamais" not in sentence or "révèle" not in sentence or "sauf" in sentence:
        return False
    # Une interdiction propre aux loups ne s'applique qu'à un loup.
    return role == Role.LOUP or "loup" not in sentence.lower()


contradictions = []
for role in ROLE_FRAGMENTS:
    for slug in PERSONALITY_FRAGMENTS:
        found = sentences(assemble_system_prompt("Ines", role, slug))
        allow = [s for s in found if allows(s, role)]
        forbid = [s for s in found if forbids(s, role)]
        if allow and forbid:
            contradictions.append((role.value, slug, allow[0], forbid[0]))

total = len(ROLE_FRAGMENTS) * len(PERSONALITY_FRAGMENTS)
verdict(bool(contradictions), f"{len(contradictions)} combinaison(s) rôle × personnalité sur {total} "
        "reçoivent à la fois une permission et une interdiction de révéler leur rôle")
for role, slug, allow, forbid in contradictions:
    print(f"   {role} × {slug} : « {allow[:70]} » / « {forbid[:70]} »")
