# Preuves reproductibles du rapport d'audit

Chaque script reproduit un ou plusieurs constats de [`../RAPPORT_AUDIT.md`](../RAPPORT_AUDIT.md).
Les scripts **ne modifient pas le code audité** : ils l'importent et le pilotent
(IA scriptée `FAKE_AI`, délais raccourcis, base SQLite jetable). Aucun appel
réseau vers un fournisseur d'IA, aucune clé API n'est nécessaire.

## Lancer

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt tiktoken
bash audit/preuves/run_all.sh          # toutes les preuves (~6 min)
python audit/preuves/p01_fuite_websocket_entre_joueurs.py   # une preuve isolée
```

Chaque constat s'affiche sous la forme `[FAILLE CONFIRMÉE] …` ou `[non reproduit] …`.
La sortie de référence obtenue le 8 décembre 2026 (commit audité `ac2e6ad`) est
enregistrée dans [`sorties_reference.txt`](sorties_reference.txt).

| Script | Constats | Ce qu'il montre |
|---|---|---|
| `p01_fuite_websocket_entre_joueurs.py` | SEC-01 | Un ancien joueur reçoit l'état privé du joueur suivant et joue à sa place |
| `p02_partie_fantome_sans_client.py` | SEC-02 | Une partie lancée par script n'est jamais abandonnée et bloque le serveur |
| `p03_pseudo_usurpation_narrateur.py` | SEC-04 | Pseudos « Narrateur. », cyrillique, « ia_2 » acceptés ; rendu dans le prompt |
| `p04_secret_key_par_defaut.py` | SEC-03 | Clé secrète publique utilisée en silence, non détectée par `check --deploy` |
| `p05_entrees_websocket_malformees.py` | SEC-06 | Trames mal formées : le consumer plante |
| `p06_latence_pire_cas_appel_ia.py` | PERF-01 | 240 s pour un tour d'IA en panne, 40 min pour un vote |
| `p07_mesure_cout_jetons.py` | COUT-01/02/05 | Mesure de référence : appels et jetons par partie, croissance par manche |
| `p08_fuite_compteur_appels_nuit.py` | FON-02 | Le compteur d'appels révèle au loup les potions de la sorcière |
| `p09_validation_sorties_agents.py` | FON-01, FON-03, COUT-04 | Texte des agents non contrôlé, taille illimitée, parseur strict, vote sans relance |
| `p10_conservation_donnees_memoire.py` | RGPD-02 | Pseudo et messages conservés après la partie |
| `p11_compte_admin.py` | SEC-05 | Mot de passe admin « 1 » accepté, aucune limite de tentatives |
| `p12_mutation_tests.py` | QUAL-06 | Bugs volontaires injectés dans une copie du code : lesquels les tests existants détectent-ils ? |

`p07` accepte deux paramètres : `python p07_mesure_cout_jetons.py <nb_parties> <latence_ia_s>`.
Il servira de banc de mesure **avant / après** les optimisations de coût.
