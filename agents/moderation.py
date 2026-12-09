"""Filtre de modération basique, commun au chat humain et aux réponses des IA.

SEC-07 : le chat d'un visiteur anonyme part chez des fournisseurs tiers sous la
clé du projet, et rien ne filtrait ce que les modèles gratuits affichent. Ce
filtre par mots-clés ne remplace pas une vraie modération (API de modération
d'un fournisseur, signalement) : il écarte les propos haineux les plus évidents.

Le vocabulaire du jeu (« tuer », « éliminer », « mort », « loup ») n'est
volontairement pas filtré : c'est le cœur du Loup-Garou.
"""

from __future__ import annotations

import re
import unicodedata

# Formes normalisées : minuscules, sans accents. Chaque terme est un mot entier.
_BLOCKED_WORDS = (
    "negres?", "negros?", "bougnoules?", "bicots?", "youpins?", "youtres?",
    "pedes?", "tarlouzes?", "gouines?", "sieg heil", "heil hitler",
)
_BLOCKED_PHRASES = (
    r"sales? (?:arabes?|noirs?|juifs?|negres?|musulmans?|chretiens?|blancs?|asiat(?:ique)?s?)",
    r"(?:mort|morts) aux (?:arabes|noirs|juifs|musulmans|chretiens|blancs|homos|gays)",
)
_BLOCKED = re.compile(r"\b(?:" + "|".join(_BLOCKED_WORDS + _BLOCKED_PHRASES) + r")\b")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_accents.split())


def is_blocked(text: str | None) -> bool:
    """True si le texte contient un propos haineux de la liste."""
    return bool(text) and _BLOCKED.search(_normalize(text)) is not None
