# Preuves du contre-audit (commit `3178845`)

Scripts de vérification cités dans [`RAPPORT_CONTRE_AUDIT.md`](../../02_contre_audit/RAPPORT_CONTRE_AUDIT.md).

## Lancer

Depuis la **racine du dépôt**, avec les dépendances de développement (`pip install -r requirements-dev.txt`) :

```bash
export FAKE_AI=1 DJANGO_SETTINGS_MODULE=config.settings_test
python audit/preuves/contre_audit/scripts/rgpd_interface/log_pseudo.py
```

Aucun script n'appelle les API Groq ou OpenRouter : ils utilisent de faux clients ou des sessions HTTP simulées. Pour s'en assurer, on peut ajouter `HTTPS_PROXY=http://127.0.0.1:9`, qui bloque toute requête sortante.

## Contenu

| Dossier | Domaine | Exemples |
|---|---|---|
| `scripts/securite/` | SEC-01 à SEC-14 | `sec02_ip.sh <port>` (limite par IP derrière un proxy, à lancer contre un Daphne local), `sec05_compte_existant.py`, `sec05_variantes.py`, `sec04_variantes.py`, `sec08_variantes.py` |
| `scripts/ia_couts/` | COUT, PERF, FON-02/03/05/11/12, IA | `fon02_paraphrases.py`, `perf_tour_complet.py`, `pire_partie.py`, `divers.py`, `fon11_fon12.py` |
| `scripts/rgpd_interface/` | RGPD, règles, interface | `log_pseudo.py`, `ip_retention.py`, `fon01_duree.py`, `fon10.py`, `rgpd03_payload.py`, `ui_partie.py` et `qual08_adapte.py` (Playwright) |
| `scripts/qualite/` | QUAL | `qual01_mort_thread.py`, `qual11_thread_bloque.py`, `qual03_adapte.py` |
| `scripts/revue/` | Relecture indépendante | `ip_limit.py`, `wolf_retry_vote.py`, `witch_timing.py`, `stats_race.py` |

## Remarques

- **Serveur local** : les scripts de serveur (`sec02_ip.sh`, `ip_limit.py`, scripts Playwright) attendent un `daphne` local lancé avec `FAKE_AI=1`. Le lancer à part et l'arrêter par son PID.
- **Réglages de vérification** : `securite/settings_verif.py` s'utilise avec `PYTHONPATH=audit/preuves/contre_audit/scripts/securite DJANGO_SETTINGS_MODULE=settings_verif`.
- **Navigateur** : les scripts Playwright demandent `pip install playwright` et un Chromium installé ; adapter le chemin de l'exécutable en tête de script si besoin.
- **Comparaison avant/après** : certains scripts comparent avec la version du premier audit. Extraire d'abord cette version :

  ```bash
  mkdir -p /tmp/loupgarou_94ab311
  git archive 94ab311 | tar -x -C /tmp/loupgarou_94ab311
  ```

- **Sorties** : les captures et journaux produits vont dans `audit/preuves/contre_audit/sorties/`.
