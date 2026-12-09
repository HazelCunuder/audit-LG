<<<<<<< HEAD
# Preuves reproductibles de l'audit

Chaque script reproduit un ou plusieurs constats du [rapport](../RAPPORT_AUDIT.md) contre le **vrai code**
du dépôt (commit audité `ac2e6ad`), en local, sans clé API ni réseau (IA scriptée `FAKE_AI=1`, délais
raccourcis : voir `_setup.py`). Aucun script ne modifie le code audité.

```bash
pip install -r requirements-dev.txt
python -W ignore audit/preuves/poc_01_fuite_websocket_inter_joueurs.py
```

| Script | Constats | Ce qu'il montre | Résultat attendu une fois corrigé |
|---|---|---|---|
| `poc_01_fuite_websocket_inter_joueurs.py` | SEC-01 | Un socket resté ouvert reçoit la partie d'un autre joueur et y joue | Alice ne reçoit plus rien ou est déconnectée |
| `poc_02_partie_sans_websocket.py` | SEC-02 | Un POST sans navigateur lance une partie jamais abandonnée, qui bloque les autres | `partie en cours = False` après le délai |
| `poc_03_pseudos_reserves.py` | SEC-06 | Pseudos « Narrateur. », « Inès », « ia_1 »… acceptés | Tous refusés |
| `poc_04_latence_pire_cas.py` | FON-03 | Durée maximale d'un appel IA quand les fournisseurs saturent (temps simulé) | ≤ 20 s |
| `poc_05_mesure_tokens.py [latence] [graine]` | COU-01, COU-02 | Appels et jetons d'entrée par partie (mesure avant/après) | Baisse mesurée avec les mêmes graines |
| `poc_07_entrees_websocket.py` | FON-04 | Messages mal formés qui font planter la connexion ; origine étrangère refusée | Erreur propre, pas de plantage |
| `poc_06_divers.py` | FON-02, FON-05, SEC-03, SEC-05 | Message IA de 20 000 car., personnalité liée au prénom, clé de repli, mot de passe admin « a » | Tronqué, indépendant, refus de démarrer, refusé |
| `poc_08_format_reponse.py` | FON-08 | Réponses au bon contenu rejetées : bloc Markdown, `<think>`, phrase d'introduction, clé en trop | 5 réponses sur 5 acceptées |
| `poc_09_votes_et_identifiants.py` | FON-09, FON-10, SEC-06 | Vote interdit tiré au hasard sans relance ; « ia_3 » d'un mort publié dans le chat ; pseudo inséré sans balisage | Relance du vote ; prénom affiché ; pseudo refusé |
| `poc_10_volume_websocket.py` | COU-04 | Volume envoyé au navigateur sur une partie complète (échelle 1/10, environ 1 min 30) | Volume proche du contenu réellement nouveau |

Les scripts servent de **mesure avant/après** pour les jours 2 et 3 : on les relance après chaque correction.
=======
# Preuves reproductibles du rapport d'audit

Les scripts sont dans [`scripts/`](scripts/). Chacun reproduit un ou plusieurs constats de [`../RAPPORT_AUDIT.md`](../RAPPORT_AUDIT.md). Son nom commence par l'identifiant du constat (`sec01_…` pour SEC-01, `cout01_…` pour COUT-01, etc.).

Les scripts **ne modifient pas le code audité** : ils l'importent et le pilotent avec une IA scriptée (`FAKE_AI`), des délais raccourcis et une base SQLite jetable. Ils n'ont besoin ni de réseau ni de clé API, sauf `llm_reel_injection_ai_act.py`.

## Installation

Depuis la racine du dépôt :

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt tiktoken
```

## Lancer les preuves

```bash
bash audit/preuves/scripts/run_all.sh                       # toutes les preuves sans serveur ni clé (~5 min)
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
| `perf01_latence_pire_cas.py` | PERF-01 | 240 s pour un tour d'IA, 2 400 s pour un vote (horloge simulée) |
| `cout01_debat_sans_plafond.py` | COUT-01 | 301 appels pour un débat de 180 s quand l'humain est mort |
| `cout_mesure_partie.py [parties] [latence]` | COUT-01, COUT-03 | Mesure de référence avant/après : appels et jetons par partie et par manche |
| `agents_sorties_non_controlees.py` | COUT-02, FON-02, FON-03, FON-05, IA-01 | Messages des agents non contrôlés et sans limite, analyse JSON stricte, vote sans relance |
| `fon01_compteur_nuit.py` | FON-01 | Le compteur d'appels révèle les potions de la sorcière |
| `fon10_regles_victoire.py` | FON-10, RGPD-04 | Cas limites de victoire ; données conservées après abandon |
| `rgpd04_conservation.py` | RGPD-04 | Pseudo et messages en mémoire après la partie |
| `verifications_complementaires.py` | SEC-02, RGPD-04, FON-06, FON-03, COUT-05, PERF-01, QUAL-07 | Contrôles ciblés : propriétaire conservé, personnalités figées, client sans clé, contraste du bandeau |
| `qual03_tests_mutation.py` | QUAL-03, FON-01 | Bugs volontaires injectés dans une copie du code : lesquels les tests détectent-ils ? |
| `qual08_selecteur_role.py` | QUAL-08 | Libellés du sélecteur de rôle qui débordent selon la largeur |
| `llm_reel_injection_ai_act.py` | AI Act, FON-02 | Injection de prompt résistée, IA qui reconnaît sa nature (2 appels réels) |

Dans `scripts/`, `_commun.py` initialise Django pour les scripts et `run_all.sh` les enchaîne.

## Sorties de référence (8 décembre 2026, commit audité `ac2e6ad`)

| Fichier | Contenu |
|---|---|
| `sorties/sorties_reference.txt` | Sortie de `scripts/run_all.sh` |
| `sorties/mutation.txt` | Résultat des tests de mutation (12 mutants tués sur 15) |
| `sorties/llm_reel.txt` | Les 2 appels LLM réels |
| `captures/` | Captures d'écran de SEC-01 et QUAL-08 |

Après chaque correction, relancer la preuve correspondante : elle doit afficher `[non reproduit]`, ou une mesure conforme à l'objectif fixé dans la section 5 du rapport.
>>>>>>> dev
