# Preuves reproductibles du rapport d'audit

Les scripts sont dans [`scripts/`](scripts/). Chacun reproduit un ou plusieurs constats de [`../RAPPORT_AUDIT.md`](../01_audit_initial/RAPPORT_AUDIT.md). Son nom commence par l'identifiant du constat (`sec01_…` pour SEC-01, `cout01_…` pour COUT-01, etc.).

Les scripts **ne modifient pas le code audité** : ils l'importent et le pilotent avec une IA scriptée (`FAKE_AI`), des délais raccourcis et une base SQLite jetable. Ils n'ont besoin ni de réseau ni de clé API, sauf `llm_reel_injection_ai_act.py`.

## Installation

Depuis la racine du dépôt :

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt tiktoken
```

## Lancer les preuves

```bash
bash audit/preuves/scripts/run_all.sh                       # toutes les preuves sans serveur ni clé, mutation comprise (~8 min)
python audit/preuves/scripts/sec01_fuite_websocket.py       # une preuve isolée
python audit/preuves/scripts/qual03_tests_mutation.py       # tests de mutation (~3 min)
python audit/preuves/scripts/cout_mesure_partie.py 20 0.5   # coût de 20 parties, IA répondant en 0,5 s
```

Chaque constat s'affiche sous la forme `[FAILLE CONFIRMÉE] …` (ou `[non reproduit] …` une fois corrigé), ou par une ligne préfixée de l'identifiant du constat.

**Preuves dans un navigateur** (`pip install playwright`, Google Chrome installé). Démarrer d'abord le serveur local avec l'IA scriptée :

```bash
python manage.py tailwind build
FAKE_AI=1 FAKE_AI_DELAY_S=0.05 HUMAN_TIMEOUT_S=60 DEBATE_DURATION_S=8 PHASE_PAUSE_S=0.3 DJANGO_DEBUG=1 \
  daphne -p 8765 config.asgi:application
```

puis, dans un autre terminal :

```bash
python audit/preuves/scripts/sec01_fuite_websocket_navigateur.py   # captures 1_… à 5_… dans captures/
python audit/preuves/scripts/qual08_selecteur_role.py              # capture qual08_selecteur_1024.png
```

**Appels LLM réels** : `python audit/preuves/scripts/llm_reel_injection_ai_act.py` lit les clés dans `.env` et fait **2 appels** (plafond de 4 requêtes HTTP).

## Contenu

| Script (`scripts/`) | Constats | Ce qu'il montre |
|---|---|---|
| `sec01_fuite_websocket.py` | SEC-01 | L'ancien joueur reçoit l'état privé du joueur suivant et joue à sa place |
| `sec01_fuite_websocket_navigateur.py` | SEC-01 | Le même scénario dans deux vrais navigateurs, avec captures |
| `sec02_partie_sans_navigateur.py` | SEC-02 | Une partie lancée par une simple requête n'est jamais abandonnée et bloque les autres visiteurs |
| `sec03_cle_secrete_par_defaut.py` | SEC-03 | Clé secrète publique utilisée en silence, non détectée par `check --deploy` |
| `sec04_pseudos_reserves.py` | SEC-04 | Pseudos « Narrateur. », cyrillique, « ia_2 » acceptés ; rendu dans le prompt |
| `sec05_compte_admin.py` | SEC-05 | Mot de passe admin « 1 » accepté ; aucune limite de tentatives |
| `sec08_trames_websocket.py` | SEC-08 | Trames mal formées qui font planter la connexion ; origine étrangère refusée |
| `perf01_latence_pire_cas.py` | PERF-01 | Pire durée d'un tour d'IA et d'une phase de vote quand les fournisseurs sont en panne, avec la chaîne de production (horloge simulée). Avant correction : 210 s et 35 min ; après : 20 s et 40 s |
| `cout01_debat_sans_plafond.py` | COUT-01 | 301 appels pour un débat de 180 s quand l'humain est mort |
| `cout_mesure_partie.py [parties] [latence]` | COUT-01, COUT-03 | Mesure de référence avant/après : appels et jetons par partie et par manche |
| `agents_sorties_non_controlees.py` | COUT-02, FON-02, FON-03, FON-05, IA-01 | Messages des agents non contrôlés et sans limite, analyse JSON stricte, vote sans relance |
| `fon01_compteur_nuit.py` | FON-01 | Le compteur d'appels révèle les potions de la sorcière |
| `fon10_regles_victoire.py` | FON-10, RGPD-04 | Cas limites de victoire ; données conservées après abandon |
| `rgpd04_conservation.py` | RGPD-04 | Pseudo et messages en mémoire après la partie |
| `verifications_complementaires.py` | SEC-02, RGPD-04, FON-06, FON-03, COUT-05, PERF-01, QUAL-07 | Contrôles ciblés : propriétaire conservé, personnalités figées, client sans clé, contraste du bandeau |
| `qual03_tests_mutation.py` | QUAL-03, FON-01 | Bugs volontaires injectés dans une copie du code : lesquels les tests détectent-ils ? |
| `qual08_selecteur_role.py` | QUAL-08 | Libellés du sélecteur de rôle qui débordent selon la largeur |
| `qual26_fil_incremental.py [chemin de Chromium]` | QUAL-26 | Nœuds retirés et ajoutés dans le fil du village pendant une partie (serveur local, IA scriptée) |
| `llm_reel_injection_ai_act.py` | AI Act, FON-02 | Injection de prompt résistée, IA qui reconnaît sa nature (2 appels réels) |
| `cout02_sortie_reelle.py [--openrouter]` | COUT-02 | Jetons produits par chaque modèle configuré pour un même tour de débat, raisonnement compris (1 appel réel par modèle) |
| `cout03_taille_prompt.py` | COUT-03 | Taille du prompt système par rôle et personnalité, et taille de l'historique envoyé à une IA jour après jour sur une partie longue de 8 jours (aucun appel réseau) |
| `fon09_regles_revelation.py` | FON-09 | Pour chacune des 15 combinaisons rôle × personnalité, le prompt réel contient-il à la fois une permission et une interdiction de révéler son rôle ? (aucun appel réseau) |

Dans `scripts/`, `_commun.py` initialise Django pour les scripts et `run_all.sh` les enchaîne.

## Sorties de référence (8 décembre 2026, commit audité `ac2e6ad`)

| Fichier | Contenu |
|---|---|
| `sorties/sorties_reference.txt` | Sortie de `scripts/run_all.sh` |
| `sorties/mutation.txt` | Résultat des tests de mutation (12 mutants tués sur 15) |
| `sorties/llm_reel.txt` | Les 2 appels LLM réels |
| `captures/` | Captures d'écran de SEC-01 et QUAL-08 |

Après chaque correction, relancer la preuve correspondante : elle doit afficher `[non reproduit]`, ou une mesure conforme à l'objectif fixé dans la section 5 du rapport.
