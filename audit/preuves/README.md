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
