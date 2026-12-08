"""Convertit audit/RAPPORT_AUDIT.md en HTML imprimable (LibreOffice fait ensuite le PDF)."""
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt

src, out = Path(sys.argv[1]), Path(sys.argv[2])
md = src.read_text(encoding="utf-8")
# Liens vers les fichiers du dépôt : on garde le texte, le PDF circule seul.
md = re.sub(r"\[([^\]]+)\]\((?!http)[^)]+\)", r"\1", md)
# Pastilles de gravité : texte coloré plutôt qu'emoji (rendu fiable dans le PDF).
badges = {"🔴": ("#b3261e", "●"), "🟠": ("#d9730d", "●"), "🟡": ("#c9a800", "●"), "🟢": ("#1e7d32", "●")}
html = MarkdownIt("commonmark", {"html": True}).enable("table").render(md)
for emoji, (color, dot) in badges.items():
    html = html.replace(emoji, f'<font color="{color}">{dot}</font>')
# Tableaux : attributs HTML (LibreOffice ignore une partie du CSS des tableaux).
html = html.replace("<table>", '<table border="1" cellpadding="4" cellspacing="0" width="100%">')
html = re.sub(r"<thead>\s*<tr>\s*(<th>\s*</th>\s*)+</tr>\s*</thead>", "", html)  # en-tête vide
# Identifiants (S-01, R-03...) : trait d'union insécable pour ne pas les couper.
html = re.sub(r"\b(SEC|RGPD|IA|FON|QUA|COU)-(\d\d)\b", "\\1\u2011\\2", html)
html = html.replace("✔", '<font color="#1e7d32">✔</font>')
html = html.replace("✅", '<font color="#1e7d32">✔</font>')
css = """
body { font-family: 'DejaVu Sans'; font-size: 9.5pt; color: #1a1a1a; }
h1, h2, h3, h4 { font-family: 'DejaVu Sans'; }
h1 { font-size: 20pt; color: #3b1f4a; border-bottom: 2px solid #3b1f4a; }
h2 { font-size: 15pt; color: #3b1f4a; margin-top: 18pt; border-bottom: 1px solid #999; }
h3 { font-size: 12pt; color: #5a2d6e; margin-top: 14pt; }
h4 { font-size: 10.5pt; color: #222; margin-top: 12pt; }
table { border-collapse: collapse; width: 100%; }
th { background: #ece6f0; }
th, td { border: 1px solid #999; padding: 3pt; font-size: 8.5pt; vertical-align: top; }
pre { background: #f4f4f4; border: 1px solid #ccc; padding: 4pt; font-family: 'DejaVu Sans Mono'; font-size: 7.5pt; }
code { font-family: 'DejaVu Sans Mono'; font-size: 8pt; }
"""
out.write_text(f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Rapport d'audit — Loups-Garous solo contre des IA</title><style>{css}</style></head>
<body>{html}</body></html>""", encoding="utf-8")
