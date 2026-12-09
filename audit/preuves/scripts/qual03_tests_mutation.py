"""QUAL-03 — Campagne de mutation ciblée : la couverture de 97-98 % garantit-elle
que les tests détectent un vrai bug ?

Chaque « mutant » introduit volontairement un bug plausible dans une COPIE
temporaire du code (le dépôt n'est jamais modifié), puis lance les deux suites
de tests existantes. Un mutant « TUÉ » est détecté par au moins un test ; un
mutant qui « SURVIT » révèle un test manquant.
Le mutant M13 est particulier : c'est le CORRECTIF de FON-01 ; s'il est « tué »,
c'est qu'un test existant verrouille le comportement fautif.
Usage depuis la racine : python audit/preuves/scripts/qual03_tests_mutation.py   (~3 min)
"""
import shutil
import subprocess
import sys
import tempfile
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[3]
ROOT = pathlib.Path(tempfile.mkdtemp()) / "copie"
shutil.copytree(REPO, ROOT, ignore=shutil.ignore_patterns(".git", ".venv", "venv", "audit", "__pycache__", "*.sqlite3"))
PY = sys.executable
MUTANTS = [
  ("M01", "engine/victory.py", "len(alive_wolves) > len(alive_others)", "len(alive_wolves) >= len(alive_others)", "Victoire des loups à la parité"),
  ("M02", "engine/actions.py", 'raise ActionInvalid("wolves cannot target other wolves")', "pass", "Un loup peut cibler un loup"),
  ("M03", "engine/actions.py", 'raise ActionInvalid("witch cannot heal herself")', "pass", "La sorcière peut se soigner"),
  ("M04", "engine/context.py", '"wolf_room_log": state.wolf_room_log if is_wolf else None', '"wolf_room_log": state.wolf_room_log', "Salon des loups envoyé aux villageois"),
  ("M05", "game/providers.py", "    if target not in allowed:\n        return None, \"Choisis une cible dans la liste.\"\n", "", "Cible humaine hors liste acceptée"),
  ("M06", "game/views.py", "    if session.is_owner(_owner(request)):\n        session.abandon()", "    session.abandon()", "N'importe qui peut abandonner la partie d'un autre"),
  ("M07", "game/consumers.py", 'if content.get("type") != "answer" or session.human is None:', "if session.human is None:", "Type de trame WebSocket non vérifié"),
  ("M08", "game/session.py", '"wolf_log": [entry(e) for e in list(state.wolf_room_log)] if wolf_visible else None', '"wolf_log": [entry(e) for e in list(state.wolf_room_log)]', "Salon des loups envoyé au navigateur d'un non-loup"),
  ("M09", "game/session.py", "            reveal = over or not p.alive or p.id == me.id or (wolf_visible and p.role == Role.LOUP)", "            reveal = True", "Tous les rôles révélés au navigateur"),
  ("M10", "game/views.py", "    if pseudo.casefold() in RESERVED_PSEUDOS:", "    if False:", "Pseudos réservés acceptés"),
  ("M11", "agents/provider.py", "escaped_text = html.escape(text, quote=False)", "escaped_text = text", "Balisage anti-injection non échappé"),
  ("M12", "game/session.py", "        self.clients: int = getattr(self, \"clients\", 0)", "        self.clients: int = getattr(self, \"clients\", 0) + 1", "Compteur de clients faussé entre deux parties"),
  ("M13", "game/session.py", "            \"ai_stats\": self._public_ai_stats(),", "            \"ai_stats\": self._public_ai_stats() if not self.engine.state.phase.value.startswith('nuit') else {\"model\": None, \"calls\": 0, \"total_tokens\": 0},", "Correctif FON-01 (gel nocturne du compteur)"),
  ("M14", "engine/day.py", "        response = request_with_retry(provider, player_id, context, attempts=2)", "        response = request_with_retry(provider, player_id, context, attempts=1)", "Plus de relance pour le vote"),
  ("M15", "engine/night.py", "    if not witch.witch_poison_used and not blind_ai_witch:", "    if not blind_ai_witch:", "Poison réutilisable"),
]
def run():
    a = subprocess.run([PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
    if a.returncode: return "pytest"
    b = subprocess.run([PY, "manage.py", "test", "game", "monitoring", "--failfast"], cwd=ROOT, capture_output=True, text=True,
                       env={"DJANGO_SETTINGS_MODULE": "config.settings", "PATH": "/usr/bin:/bin", "HOME": str(ROOT)})
    return "manage.py test" if b.returncode else None
killed = 0
for mid, rel, old, new, label in MUTANTS:
    p = ROOT / rel; src = p.read_text()
    assert src.count(old) == 1, (mid, old)
    p.write_text(src.replace(old, new))
    try: by = run()
    finally: p.write_text(src)
    killed += bool(by)
    print(f"{mid} {'TUÉ   ' if by else 'SURVIT'} {label}" + (f"  (détecté par {by})" if by else ""))
print(f"Mutants tués : {killed}/{len(MUTANTS)} (M13 = correctif FON-01 refusé par un test existant)")
shutil.rmtree(ROOT.parent, ignore_errors=True)
