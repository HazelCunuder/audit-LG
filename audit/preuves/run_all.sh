#!/usr/bin/env bash
# Rejoue toutes les preuves du rapport d'audit. Prérequis : pip install -r requirements-dev.txt tiktoken
# Usage depuis la racine du dépôt : bash audit/preuves/run_all.sh
set -u
cd "$(dirname "$0")"
PY="${PYTHON:-python}"
for script in p*.py; do
  echo "=================== $script"
  "$PY" "$script" 2>&1 | grep -v -E "RuntimeWarning|tracemalloc|^  File |^    |^Traceback|^\s*\^+$|_ready.clear|^$"
done
