"""PoC FON-08 : des réponses de modèle courantes, au bon contenu, sont rejetées.

Cause : parse_response (agents/schema.py:52-60) exige un JSON pur, sans texte autour,
avec exactement les clés "message" et "action". Les appels n'imposent pas de format
JSON aux fournisseurs (agents/client.py:84-90). Une réponse rejetée devient None :
le tour de parole est perdu, ou le vote est tiré au hasard, mais ses jetons sont payés.
"""
import _setup  # noqa: F401

from agents.schema import ResponseParseError, parse_response

VALIDE = '{"message": "Je soupçonne Sarah.", "action": {"type": "day_vote", "target": "ia_3"}}'
CAS = {
    "JSON pur (attendu)": VALIDE,
    "bloc de code Markdown": "```json\n" + VALIDE + "\n```",
    "raisonnement <think> avant le JSON": "<think>Sarah a voté contre moi...</think>\n" + VALIDE,
    "phrase d'introduction": "Voici ma réponse : " + VALIDE,
    "clé en trop": VALIDE[:-1] + ', "raison": "vote logique"}',
}
for nom, texte in CAS.items():
    try:
        parse_response(texte)
        print(f"{nom:<38} -> accepté")
    except ResponseParseError as exc:
        print(f"{nom:<38} -> REJETÉ ({exc})")
