#!/usr/bin/env bash
# Régénère audit/RAPPORT_AUDIT.pdf à partir de audit/RAPPORT_AUDIT.md.
# Prérequis : python3 avec markdown-it-py, LibreOffice (paquet libreoffice).
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
python3 audit/outils/md_vers_html.py audit/RAPPORT_AUDIT.md "$tmp/RAPPORT_AUDIT.html"
libreoffice --headless --convert-to pdf:writer_web_pdf_Export --outdir "$tmp" "$tmp/RAPPORT_AUDIT.html" >/dev/null
mv "$tmp/RAPPORT_AUDIT.pdf" audit/RAPPORT_AUDIT.pdf
rm -rf "$tmp"
echo "audit/RAPPORT_AUDIT.pdf régénéré"
