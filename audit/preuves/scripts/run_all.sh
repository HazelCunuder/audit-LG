#!/usr/bin/env bash
# Rejoue toutes les preuves qui ne demandent ni serveur, ni navigateur, ni clé API.
# Prérequis : pip install -r requirements-dev.txt tiktoken
# Usage depuis la racine du dépôt : bash audit/preuves/scripts/run_all.sh
set -u
cd "$(dirname "$0")/../../.."
PY="${PYTHON:-python}"
for script in \
  sec01_fuite_websocket sec02_partie_sans_navigateur sec03_cle_secrete_par_defaut \
  sec04_pseudos_reserves sec05_compte_admin sec08_trames_websocket \
  perf01_latence_pire_cas cout01_debat_sans_plafond cout_mesure_partie \
  agents_sorties_non_controlees fon01_compteur_nuit fon10_regles_victoire \
  rgpd04_conservation verifications_complementaires cout03_taille_prompt fon09_regles_revelation \
  sec10_limite_ip_proxy sec11_pseudo_antislash fon11_duree_phase_sorciere \
  qual03_tests_mutation; do
  echo "=================== $script"
  "$PY" -W ignore "audit/preuves/scripts/$script.py" 2>&1 \
    | grep -v -E "RuntimeWarning|tracemalloc|^  File |^    |^Traceback|^\s*\^+$|_ready.clear|^$"
done
