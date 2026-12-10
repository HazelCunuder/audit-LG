"""Contre-audit FON-11 / FON-12 : ce que reçoivent réellement les IA (aucun appel réseau)."""
import os, random, re, sys
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
from agents.provider import AIActionProvider
from agents.prompts import PERSONALITY_FRAGMENTS, assemble_system_prompt
from engine.context import build_context
from engine.models import Phase, Role
from engine.roster import FEMININE_NAMES, new_game

st = new_game("Camille", rng=random.Random(0)); st.phase = Phase.JOUR_DEBAT
ia = {k: p for k, p in st.players.items() if not p.is_human}
prov = AIActionProvider(None, {k: p.pseudo for k, p in ia.items()}, {k: p.role for k, p in ia.items()}, {k: p.personality for k, p in ia.items()})
prov.set_player_name("human", "Camille")
pid = next(iter(ia))
user = prov._build_user_content(pid, build_context(st, st.players[pid], []))
system = prov._system_prompts[pid]
print("FON-11 prompt système contient « humain » :", "humain" in system.lower(),
      "| message utilisateur contient l'identifiant « human » :", bool(re.search(r"\bhuman\b", user)))
print("   ", next(l for l in user.splitlines() if l.startswith("Joueurs vivants")))
masc = ["très mauvais joueur", "très mauvais perdant", "stratège froid", "Anxieux", "charmant, chaleureux", "extrêmement impatient", "méthodique"]
hits = []
for nom in sorted(FEMININE_NAMES):
    for slug in PERSONALITY_FRAGMENTS:
        p = assemble_system_prompt(nom, Role.VILLAGEOIS, slug)
        found = [m for m in masc if m in p]
        if found and "accorde au féminin" in p:
            hits.append((nom, slug, found))
print(f"FON-12 combinaisons prénom féminin × personnalité avec adjectifs au masculin : {len(hits)}/{len(FEMININE_NAMES)*len(PERSONALITY_FRAGMENTS)}")
for h in hits[:5]: print("   ", h)
