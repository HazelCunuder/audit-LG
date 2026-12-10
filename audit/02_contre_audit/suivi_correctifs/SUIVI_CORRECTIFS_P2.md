# Suivi des correctifs P2 — contre-audit

Ce document complète [`RAPPORT_CONTRE_AUDIT.md`](../RAPPORT_CONTRE_AUDIT.md) et [`REPARTITION_TACHES.md`](../REPARTITION_TACHES.md) pour le bloc P2 (agents IA, coûts, CI) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise, à traiter une fois les tâches prévues terminées ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

Aucun pour l'instant.

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `fix(QUAL-20a): isolate tests from local .env and default OpenRouter models`

**Problème.** La CI était rouge depuis le 9 décembre : 3 tests de COUT-05 passaient en local et échouaient en CI ([QUAL-20](../RAPPORT_CONTRE_AUDIT.md#qual-20)). Il y avait deux causes :
- `config/settings.py` chargeait le `.env` du poste **y compris pendant les tests**. En local, `.env` définit `OPENROUTER_MODELS` ; en CI, il n'y a pas de `.env`.
- `OpenRouterClient` n'avait aucun modèle par défaut. Sans `OPENROUTER_MODELS`, une clé OpenRouter seule ne servait à rien, et `game.E002` affirmait à tort que « les clés sont vides ».

Plus largement, le résultat de la suite dépendait du poste : clés, modèles, `FAKE_AI`, et toute autre variable du `.env`. Un test qui construisait un vrai client pouvait même trouver les vraies clés.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Lecture du `.env` | `config/settings.py` | `.env` n'est lu que si `DJANGO_DOTENV` ne vaut pas `0`. Le développement local ne change pas. |
| Réglages de test | `config/settings_test.py` | `DJANGO_DOTENV=0` ; clés et listes de modèles des fournisseurs retirées de l'environnement (aucun test ne peut appeler un vrai fournisseur) ; `FAKE_AI=1` fixé dans l'environnement, comme en CI, pour que les process lancés par les tests le voient aussi. |
| Tests des réglages de production | `tests/test_settings.py` | Une seule fonction, `subprocess_env`, construit l'environnement des process neufs : sans variables `DJANGO_*` et sans `.env` (`DJANGO_DOTENV=0`). |
| Modèles OpenRouter | `agents/client.py` | `OpenRouterClient.DEFAULT_MODELS` : les deux modèles de `render.yaml` et `.env.example`. Une clé seule active le secours, comme pour Groq. |
| Raison explicite | `agents/client.py` | Nouvelle propriété `missing_configuration` : « GROQ_API_KEY vide » ou « aucun modèle utilisable dans OPENROUTER_MODELS » (par exemple quand seuls des routeurs refusés par RGPD-03 sont configurés). `configured` s'appuie dessus ; l'erreur levée sans clé la reprend. |
| Contrôles système | `game/checks.py` | `game.W001` et `game.E002` nomment ce qui manque, fournisseur par fournisseur : « Aucun fournisseur d'IA utilisable (Groq : GROQ_API_KEY vide ; OpenRouter : OPENROUTER_API_KEY vide). » |
| Journal | `game/providers.py` | Même message quand une partie est lancée sans fournisseur. |
| Documentation | `.env.example`, `README.md` | Une liste OpenRouter vide prend les modèles par défaut. |
| Tests | `game/tests/test_providers.py`, `tests/agents/test_client.py` | Les tests fixent eux-mêmes clés **et** listes de modèles (`provider_env`). L'ancien test qui imposait une liste vide sans `OPENROUTER_MODELS` verrouillait la cause du défaut : il vérifie maintenant les modèles par défaut. |

**Pourquoi cette solution.**
- **Corriger seulement les 3 tests** les aurait fait passer, mais un prochain test dépendant du `.env` aurait recassé la CI. Isoler les réglages de test traite la cause.
- **Les modèles OpenRouter par défaut** corrigent le défaut de fond. Une configuration valide (une clé seule) était refusée sans explication.
- **Le `.env` reste lu en développement** : seul le lancement des tests change.

**Tests.**
- 916 tests `pytest`, tous verts, dans quatre conditions :
  - en local, avec le vrai `.env` ;
  - dans les conditions exactes de la CI (export propre sans `.env`, `FAKE_AI=1`), trois exécutions de suite ;
  - sans `FAKE_AI` dans le shell ;
  - avec un `.env` piégeux (`DJANGO_SECRET_KEY`, `DJANGO_DEBUG=1`, clé Groq factice, `FAKE_AI=0`, durée de débat modifiée).
- `ruff check .` sans remarque, aucune migration manquante.
- Nouveaux tests :
  - `tests/test_test_settings.py` : `.env` jamais lu avec `config.settings_test` (vérifié dans un process neuf, sans dépendre de l'existence d'un `.env`), toujours lu en développement, désactivable par `DJANGO_DOTENV=0` ; aucune clé ni liste de modèles visible des tests ; `FAKE_AI` actif ; process neufs des tests de réglages sans `.env` ;
  - raison explicite pour chaque cas (clé absente, vide, aucun modèle, routeurs seuls) ;
  - clé seule suffisante pour Groq et OpenRouter ;
  - modèles par défaut identiques à `render.yaml` et `.env.example` ;
  - messages exacts de `game.E002` et du journal.
- 14 des nouveaux tests échouent sur le code précédent ; tous passent après.
- Preuves rejouées sans changement : `verifications_complementaires.py` (COUT-05 : 0 requête sans clé), `perf01_latence_pire_cas.py`, `agents_sorties_non_controlees.py`.
- `check --deploy --fail-level ERROR` réel : sans clé, `game.E002` avec le nouveau message ; avec seulement `OPENROUTER_API_KEY`, aucune erreur.

**Relecture.** La première version isolait les tests du `.env`, mais pas les process neufs lancés par `tests/test_settings.py`. Ceux-ci retirent les variables `DJANGO_*`, donc aussi `DJANGO_DOTENV`, et relisaient le `.env` du poste. Avec une `DJANGO_SECRET_KEY` dans son `.env`, cas courant en local, un développeur voyait échouer `test_production_refuses_to_start_without_secret_key`. Corrigé par `subprocess_env`, et vérifié avec un `.env` piégeux.

**Limites connues.**
- **Reste de QUAL-20, traité par les autres blocs :**
  - test instable `LoggingTests::test_automatic_abandon_reason_is_logged` et 3 erreurs `ruff` des tests de P1 (QUAL-20 b) ;
  - `test_check_deploy_has_no_security_warning` (QUAL-20 c) : il ne dépend plus du shell, puisque les réglages de test fixent `FAKE_AI`. Il reste à le rendre explicite (`FAKE_AI` ou une clé dans `PRODUCTION_ENV`), pour qu'il ne dépende pas des réglages de test.
- **CI obligatoire avant fusion** : c'est un réglage du dépôt sur GitHub (règle de protection des branches `main` et `dev`, statut « Tests et linter » requis), pas un fichier. Il doit être activé par un·e administrateur·rice du dépôt.
