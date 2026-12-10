# Loup-Garou — solo avec des IA

Jouable en ligne ici : https://loups-garous-wtmj.onrender.com/

Une partie de Loup-Garou jouable dans le navigateur : **un joueur humain affronte 5 agents IA**, chacun avec sa personnalité, qui débattent, accusent et votent comme de vrais joueurs.

Projet réalisé dans le cadre de la formation Simplon.

## Principe

- **Rôles** : Loup, Villageois, Sorcière.
- **Déroulé** : nuit (les loups choisissent une victime, la sorcière soigne ou empoisonne) → jour (débat libre, puis vote d'élimination) → les villageois gagnent quand plus aucun loup n'est vivant ; les loups gagnent dès qu'ils sont strictement plus nombreux que les autres joueurs vivants (jamais à égalité). Règle validée par le studio le 9 décembre 2026.
- **« L'IA propose, le moteur valide »** : les agents répondent en JSON, mais seul le moteur de jeu (côté serveur) modifie l'état de la partie, après validation. Une réponse invalide, trop lente ou en erreur déclenche un repli : la partie ne reste jamais bloquée.
- Le joueur humain dispose d'un délai (60-90 s) avec décompte à l'écran ; au-delà, un repli joue à sa place.

## Architecture

| Dossier | Rôle |
|---|---|
| `engine/` | Moteur de règles autoritaire : état, phases jour/nuit, actions, victoire, repli |
| `agents/` | Agents IA : prompts de personnalité, schéma d'action, client Groq, repli OpenRouter |
| `game/` | Front Django + WebSockets (Channels), templates, Tailwind, session de partie |
| `monitoring/` | Suivi du coût en jetons par manche (modèles Django `Game` / `RoundCost`) |
| `config/` | Réglages Django / ASGI |
| `tests/`, `game/tests/`, `monitoring/tests/` | Tests du moteur, des agents, du front et du suivi des coûts |
| `docs/` | Spécification du moteur, plans, répartition de l'équipe |

Stack : Django 5.2, Django Channels + Daphne, Tailwind (`django-tailwind-cli`), WhiteNoise.
Fournisseurs LLM : Groq (palier gratuit, liste de modèles) puis OpenRouter (modèles Gemma gratuits nommés, hébergeurs sans collecte de données) si tous les modèles Groq sont à quota.

> L'état de la partie vit **en mémoire** et la couche Channels est `InMemory` : une seule instance, **une seule partie à la fois**.
> La base de données (PostgreSQL en production, SQLite en local) ne sert qu'au suivi des jetons consommés par manche.

## Installation

Prérequis : **Python 3.12** (version utilisée en production) et un accès réseau au premier `tailwind build`, qui télécharge l'exécutable Tailwind dans la version figée par `TAILWIND_CLI_VERSION` (`config/settings.py`). Pour changer de version, mettre à jour ce réglage et l'empreinte SHA-256 vérifiée dans `render.yaml`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # ou requirements.txt sans les outils de test
cp .env.example .env        # puis renseigner les clés
python manage.py tailwind build
python manage.py migrate     # crée la base (SQLite local par défaut)
```

Trois fichiers de dépendances :
- `requirements.txt` : les dépendances directes de l'app, avec des bornes de versions ;
- `requirements.lock` : les versions exactes de toutes les dépendances, avec leurs empreintes. C'est ce que Render installe (`pip install --require-hashes -r requirements.lock`). Après toute modification de `requirements.txt`, le régénérer avec la commande écrite en tête du fichier ; la CI vérifie qu'il est à jour ;
- `requirements-dev.txt` : reprend `requirements.txt` (`-r`) et ajoute les outils de développement (`pytest`, `ruff`, `pip-audit`). À utiliser en local.

Dependabot (`.github/dependabot.yml`) propose chaque semaine les mises à jour disponibles.

## Lancer en local

```bash
# Avec une IA scriptée, sans clé API (pratique pour tester l'interface)
FAKE_AI=1 DJANGO_DEBUG=1 python manage.py runserver

# Avec de vrais agents : renseigner GROQ_API_KEY (et OPENROUTER_API_KEY en repli) dans .env
DJANGO_DEBUG=1 python manage.py runserver
```

Puis ouvrir <http://127.0.0.1:8000>.

### Variables d'environnement

Toutes sont décrites dans `.env.example`.

| Variable | Description |
|---|---|
| `GROQ_API_KEY` / `GROQ_MODELS` | Fournisseur principal (sans clé : OpenRouter seul). Sans aucune des deux clés (et sans `FAKE_AI=1`) : avertissement `game.W001` au lancement en développement, erreur `game.E002` qui fait échouer le build de production (`check --deploy`) |
| `OPENROUTER_API_KEY` | Clé OpenRouter (secours, palier gratuit). Sans clé, OpenRouter n'est jamais appelé |
| `OPENROUTER_MODELS` | Modèles séparés par des virgules, essayés dans l'ordre (vide : les deux modèles Gemma gratuits de `render.yaml`) |
| `DJANGO_DEBUG` | `1` en local uniquement |
| `DJANGO_SECRET_KEY` | **Obligatoire hors DEBUG** : sans elle, le serveur refuse de démarrer ; une clé triviale (moins de 32 caractères ou de 5 caractères distincts) fait échouer le build (`config.E002`). Sur Render, générée automatiquement |
| `DJANGO_ADMIN_URL` | Adresse de l'admin (ex. `gestion-7f3k2`) ; `admin` par défaut en local ; **obligatoire en production** : sans elle, `check --deploy` lève l'erreur `config.E001` et le build échoue |
| `DATABASE_URL` | Base PostgreSQL du suivi des coûts (vide = `db.sqlite3` local) |
| `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD` / `DJANGO_SUPERUSER_EMAIL` | Compte de l'admin, créé au build par `manage.py ensure_admin` s'il n'existe pas ; mot de passe de 12 caractères minimum, identifiant non évident (pas `admin`, `root`…) |
| `SECURE_HSTS_SECONDS` | Durée HSTS hors DEBUG (3600 par défaut) ; à passer à `31536000` (1 an) une fois le HTTPS vérifié en production (`docs/exploitation.md`) |
| `PRIVACY_CONTACT_EMAIL` | Contact pour exercer ses droits, affiché sur la page de confidentialité ; **obligatoire en production** (`game.E001`) |
| `LEGAL_PUBLISHER` / `LEGAL_PUBLISHER_ADDRESS` / `LEGAL_PUBLICATION_DIRECTOR` | Éditeur, adresse et directeur de la publication, affichés sur `/mentions-legales/` ; **obligatoires en production** : vides, ils font échouer le build (`game.E001`) |
| `MINIMUM_AGE` | Âge minimum affiché sur l'accueil et sur la page de confidentialité (15 ans, décision du studio) |
| `FAKE_AI` / `FAKE_AI_DELAY_S` | `1` pour une IA scriptée locale, et son délai de réponse simulé (0,4 s) |
| `HUMAN_TIMEOUT_S` | Délai laissé à l'humain pour agir (75 s) |
| `DEBATE_DURATION_S` | Durée maximale du débat de jour (180 s ; il s'arrête avant, après 2 tours de parole par joueur) |
| `GAME_STALL_S` | Partie en cours sans avancée depuis ce délai : `/healthz/` répond 503 et Render redémarre le service (300 s par défaut, 60 s minimum) |
| `AI_CALLS_ENABLED` | `0` coupe tous les appels IA (personnages scriptés), même si la base est expirée ; coupe-circuit de secours, l'admin restant le levier normal |
| `AI_TOKEN_BUDGET` | Jetons maximum par partie (150 000 par défaut) ; au-delà, les IA passent leur tour et le joueur est prévenu |
| `AI_DAILY_TOKEN_BUDGET` | Jetons maximum de tout le site sur 24 heures glissantes (par défaut, le quota gratuit de Groq moins `AI_TOKEN_BUDGET` : 450 000) ; au-delà, l'accueil l'annonce et aucune nouvelle partie n'est lancée |
| `PHASE_PAUSE_S` | Pause entre deux phases (2,5 s) |
| `WITCH_PHASE_S` | Durée minimale de la phase d'une sorcière IA, pour ne pas trahir ses potions (12 s) |
| `IDLE_ABANDON_S` | Délai sans fenêtre de jeu ouverte avant d'abandonner la partie (30 s) |

## Suivi des coûts (admin)

Les jetons consommés par manche sont consultables dans l'admin Django, en lecture seule : <http://127.0.0.1:8000/admin/> en local. En production, l'admin est à `https://<hôte>/<DJANGO_ADMIN_URL>/`, jamais sur `/admin/`.

```bash
python manage.py createsuperuser   # en local
```

Sur Render (pas de shell sur l'offre gratuite), renseigner `DJANGO_SUPERUSER_USERNAME` et `DJANGO_SUPERUSER_PASSWORD` dans le dashboard : le compte est créé au build suivant.

Exploitation en production (adresse de l'admin, coupe-circuit IA, export de la base avant son expiration à 30 jours) : voir [`docs/exploitation.md`](docs/exploitation.md).

## Tests

```bash
pip install -r requirements-dev.txt
pytest                      # toute la suite : moteur, agents, front et suivi des coûts
ruff check .                # style
mypy                        # types (configuration et dette connue dans mypy.ini)
```

`pytest` lance toute la suite (`tests/`, `game/tests/`, `monitoring/tests/`, plus de 900 tests) grâce à `pytest-django`. Pour reproduire la CI, lancer `FAKE_AI=1 pytest` depuis un clone sans `.env`.

## Déploiement

Configuré pour [Render](https://render.com) (offre gratuite) via `render.yaml` : build Tailwind + `collectstatic`, démarrage par `daphne`. Renseigner les clés API dans le dashboard Render.

## Limites connues

- **Une seule partie à la fois** pour tout le site : l'état vit en mémoire d'un seul process (voir l'audit, QUAL-02).
- **Démarrage à froid** : l'offre gratuite de Render met le service en veille après environ 15 minutes sans trafic. Le premier chargement suivant prend jusqu'à une minute, et une partie en cours est perdue au redémarrage. L'accueil en avertit les joueurs ; détails dans `docs/exploitation.md`.
- **Base de suivi gratuite supprimée après 30 jours** : l'exporter avant (voir `docs/exploitation.md`).
- **Quotas gratuits** des fournisseurs d'IA : quand ils sont épuisés, les IA passent leur tour ou votent au hasard, et un bandeau « IA injoignables » s'affiche.

## Équipe

- **Umberto** — moteur de jeu et intégration des agents IA
- **Ethan** — front Django/Tailwind, WebSockets, déploiement
