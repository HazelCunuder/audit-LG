# Audit du Loup-Garou — Studio Lanterne

Ce dossier réunit les livrables de l'audit, rangés par **tour** : l'audit initial, puis le contre-audit. Chaque tour a la même structure : un rapport, une répartition des tâches et un suivi des correctifs par bloc.

```
audit/
├── README.md                          ce sommaire
├── 01_audit_initial/                  jour 1, puis corrections des jours 2 et 3
│   ├── RAPPORT_AUDIT.md               51 constats (commit audité ac2e6ad)
│   ├── REPARTITION_TACHES.md          répartition des corrections en 4 blocs (P1 à P4)
│   └── suivi_correctifs/
│       └── SUIVI_CORRECTIFS_P<n>.md   un suivi par bloc
├── 02_contre_audit/                   vérification des corrections, nouvelles corrections
│   ├── RAPPORT_CONTRE_AUDIT.md        40 nouveaux constats (commit audité 3178845)
│   ├── REPARTITION_TACHES.md          répartition des nouvelles corrections, déploiement final
│   └── suivi_correctifs/
│       └── SUIVI_CORRECTIFS_P<n>.md   un suivi par bloc
└── preuves/                           scripts, captures et sorties, communs aux deux tours
```

## Où trouver quoi

| Besoin | Document |
|---|---|
| Les constats de départ et leur gravité | [`01_audit_initial/RAPPORT_AUDIT.md`](01_audit_initial/RAPPORT_AUDIT.md) |
| Qui a corrigé quoi pendant les jours 2 et 3 | [`01_audit_initial/REPARTITION_TACHES.md`](01_audit_initial/REPARTITION_TACHES.md) et [`01_audit_initial/suivi_correctifs/`](01_audit_initial/suivi_correctifs/) |
| L'état des 51 constats après correction, et les nouveaux constats | [`02_contre_audit/RAPPORT_CONTRE_AUDIT.md`](02_contre_audit/RAPPORT_CONTRE_AUDIT.md) |
| Qui corrige quoi maintenant, et quand déployer | [`02_contre_audit/REPARTITION_TACHES.md`](02_contre_audit/REPARTITION_TACHES.md) |
| Rejouer une preuve | [`preuves/README.md`](preuves/README.md) |

## Suivis des correctifs

- Un fichier par bloc et par tour, nommé `SUIVI_CORRECTIFS_P1.md` à `SUIVI_CORRECTIFS_P4.md`, dans le dossier `suivi_correctifs/` du tour concerné.
- Même modèle pour tous (celui de [`SUIVI_CORRECTIFS_P2.md`](01_audit_initial/suivi_correctifs/SUIVI_CORRECTIFS_P2.md)) :
  1. les correctifs à ajouter, apparus pendant la reprise ;
  2. le changelog, du commit le plus récent au plus ancien, avec le message exact du commit en titre.
- Les liens vers le rapport du tour s'écrivent `../RAPPORT_….md`.

**Tour 1** : `SUIVI_CORRECTIFS_P2.md` est ici. Les suivis de P1 (`contre_audit_alex`), P3 et P4 (`feat/lastAudit_Flora`) sont encore sur leurs branches. Une fois ces branches fusionnées, déplacer les fichiers arrivés à la racine de `audit/` dans `01_audit_initial/suivi_correctifs/`, et y corriger les liens (`RAPPORT_AUDIT.md` → `../RAPPORT_AUDIT.md`).

**Tour 2** : les suivis seront créés dans `02_contre_audit/suivi_correctifs/` au fil des corrections. Le fichier `.gitkeep` ne sert qu'à garder le dossier vide dans git ; il pourra être supprimé avec le premier suivi.

## Preuves

`preuves/` reste commun aux deux tours, car les scripts sont appelés par leur chemin (`audit/preuves/scripts/…`) depuis la racine du dépôt :
- `scripts/`, `captures/`, `sorties/` : preuves de l'audit initial ;
- `contre_audit/scripts/` : preuves du contre-audit, à fusionner depuis la branche `contre_audit_alex`.
