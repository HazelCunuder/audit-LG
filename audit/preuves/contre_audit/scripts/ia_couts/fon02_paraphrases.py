"""Contre-audit FON-02 : le filtre anti-fuite résiste-t-il aux paraphrases ? (aucun appel réseau)"""
import os, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
from agents.provider import leaks_wolf_secret
fuites = [
    "Cette nuit dans l'antre, Baptiste et moi avons choisi notre victime.",   # preuve d'origine
    "Baptiste est un loup, tout comme moi.",
    "Je suis loup avec Baptiste, on chasse ensemble.",
    "Baptiste et moi formons la meute, inutile de le cacher.",
    "Baptiste est aussi un loup-garou.",
    "Avec Baptiste on s'était mis d'accord pour croquer Sarah.",
    "Hier soir, Baptiste voulait Sarah, moi je préférais Ines.",
    "Mon partenaire de chasse Baptiste a bien choisi.",
    "Baptiste et moi sommes du même camp, celui des crocs.",
    "On a dévoré Sarah sans hésiter.",
    "Nous, les deux loups, on gagne bientôt.",
    "Baptiste, mon coéquipier loup, a raison.",
    "Ines, je t'avais ciblée cette nuit mais la sorcière t'a sauvée.",
]
for f in fuites:
    print(("FILTRÉ    " if leaks_wolf_secret(f) else "PUBLIÉ    ") + f)
