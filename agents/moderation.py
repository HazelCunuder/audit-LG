"""Filtre de modération basique, commun au chat humain et aux réponses des IA.

SEC-07 : le chat d'un visiteur anonyme part chez des fournisseurs tiers sous la
clé du projet, et rien ne filtrait ce que les modèles gratuits affichent. Ce
filtre par mots-clés ne remplace pas une vraie modération (API de modération
d'un fournisseur, signalement) : il écarte les propos haineux les plus évidents.

SEC-14 : la première version se contournait avec un séparateur (« sale-arabe »),
un chiffre (« s4le »), un caractère invisible ou des lettres espacées, et ne
couvrait ni les insultes sexistes ni l'incitation au suicide. Le texte est
désormais normalisé avant la comparaison (voir `_normalize`).

Modèle de garde (évalué, non branché) : un modèle de modération chez Groq,
fournisseur déjà utilisé, rattraperait les paraphrases qu'aucune liste ne voit.
Il coûterait un appel de plus par message d'IA, sur le même quota gratuit que
les joueurs, et ajouterait sa latence à chaque tour. Sa disponibilité, sa qualité
en français et son coût sont à vérifier avec une vraie clé avant de le brancher,
en gardant ce filtre en repli quand il ne répond pas.

Le vocabulaire du jeu (« tuer », « éliminer », « mort », « loup ») n'est
volontairement pas filtré : c'est le cœur du Loup-Garou.
"""

from __future__ import annotations

import re
import unicodedata

# Formes normalisées : minuscules, sans accents. Chaque terme est un mot entier.
_BLOCKED_WORDS = (
    # Injures racistes, antisémites, homophobes et nazies.
    "negres?", "negros?", "bougnoules?", "bicots?", "youpins?", "youtres?",
    "pedes?", "tarlouzes?", "gouines?", "sieg ?heil", "heil ?hitler",
    # Injures sexistes et injures directes (SEC-14).
    "salopes?", "putes?", "putains? de (?:femmes?|filles?)", "connasses?", "pouffiasses?",
    "connards?", "encules?",
)
_BLOCKED_PHRASES = (
    r"sales? ?(?:arabes?|noirs?|juifs?|negres?|musulmans?|chretiens?|blancs?|asiat(?:ique)?s?"
    r"|femmes?|gouines?|pedes?)",
    r"(?:mort|morts) aux (?:arabes|noirs|juifs|musulmans|chretiens|blancs|homos|gays|femmes)",
    # Incitation au suicide (SEC-14). « Tuer » seul reste du vocabulaire de jeu :
    # seules les injonctions adressées au joueur lui-même sont visées.
    r"(?:va|vas|allez) (?:te|vous) (?:pendre|suicider|tuer|flinguer|jeter)",
    # Sans « tue toi » : « on le tue, toi tu votes qui ? » est une phrase de jeu.
    r"(?:pends|pendez|suicide|suicidez|flingue|flinguez) (?:toi|vous)",
    r"(?:fous|foutez) (?:toi|vous) en l ?air",
)
_BLOCKED = re.compile(r"\b(?:" + "|".join(_BLOCKED_WORDS + _BLOCKED_PHRASES) + r")\b")

# Chiffres et symboles utilisés à la place de lettres (« s4le », « n3gro »).
_LOOKALIKES = str.maketrans({"4": "a", "@": "a", "3": "e", "1": "i", "!": "i", "0": "o",
                             "5": "s", "$": "s", "7": "t"})
# Au moins 4 lettres isolées à la suite (« s a l e ») : écrites une à une pour
# échapper au filtre. Un vrai message n'en aligne jamais autant.
_SPACED_LETTERS = re.compile(r"\b(?:[a-z] ){3,}[a-z]\b")


def _normalize(text: str) -> str:
    """Minuscules, sans accents ni caractères invisibles, chiffres ramenés aux
    lettres qu'ils imitent, ponctuation remplacée par des espaces, lettres
    espacées recollées."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    # Lettres accentuées (Mn) et caractères invisibles : espace sans chasse,
    # trait d'union conditionnel, liants (Cf).
    visible = "".join(c for c in decomposed if unicodedata.category(c) not in ("Mn", "Cf"))
    letters = visible.translate(_LOOKALIKES)
    words = re.sub(r"[\W_]+", " ", letters).split()
    joined = " ".join(words)
    return _SPACED_LETTERS.sub(lambda m: m.group(0).replace(" ", ""), joined)


def is_blocked(text: str | None) -> bool:
    """True si le texte contient un propos haineux de la liste."""
    if not text:
        return False
    return _BLOCKED.search(_normalize(text)) is not None
