# Suivi des correctifs P4 — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](REPARTITION_TACHES.md) pour le bloc P4 (sécurité, configuration, outillage et exploitation) :

1. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `refactor(QUAL-05): une seule boucle de partie, reset() sans getattr`

**Problème.** Deux boucles de partie existaient, `GameEngine.play` pour les tests et `GameSession._run` pour le serveur, et pouvaient diverger. `reset()` conservait la boucle asyncio, le compteur de clients et les minuteurs par `getattr`, ce qui a contribué à SEC-01 ([QUAL-05](RAPPORT_AUDIT.md#qual-05)). Ce commit est la seconde partie de QUAL-05, faite après la fusion de SEC-01 et SEC-02 (P1).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Boucle unique | `engine/engine.py`, `game/session.py` | `GameEngine.play` est la seule boucle. Le serveur y branche ses annonces, pauses, chrono du débat et arrêt sur abandon par des points d'accroche : `GameLoopHooks` (moteur) et `_SessionLoopHooks` (session). Constante `MAX_CYCLES`. |
| `reset()` | `game/session.py` | La boucle asyncio, le compteur de clients et les trois minuteurs appartiennent au serveur : créés une seule fois dans `__init__`, jamais touchés par `reset()`. |
| Lint | `ruff.toml` | L'exception B023 (capture de `deadline` dans une lambda) est retirée : la lambda a disparu. |

**Tests.**
- Les invariants sur 300 parties passent par la boucle du serveur, avec un contrôle de l'ordre des phases. Un bug de boucle (jour sauté) fait échouer 300 parties sur 300.
- Session : le serveur utilise `GameEngine.play` ; chrono et arrêt passent par les points d'accroche ; `reset()` garde l'état du serveur.
- Mutation : M12 visait la ligne `getattr` supprimée (mutant équivalent) ; il vise maintenant la remise à zéro dans `start()`, et il est tué.

---

### `test(QUAL-03): campagne de mutation adaptée, test pour le mutant M06`

**Problème.** Depuis SEC-03, le second lanceur (`manage.py test`) plantait sans clé secrète, et chaque mutant était compté à tort comme « tué ». M06 (n'importe qui peut abandonner la partie d'un autre) survivait.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Campagne de mutation | `audit/preuves/scripts/qual03_tests_mutation.py` | Ancre de M10 mise à jour (SEC-04) ; lanceur unique `pytest` ; M13 redécrit depuis FON-01. |
| Test | `game/tests/test_web.py` | Un autre visiteur ne peut pas abandonner la partie. Il échoue avec le mutant et passe sans. |

**Mesures.** 12 mutants tués sur 15 avant ce test. Restaient M12 (traité par `8c36aaa`) et M14 (relance du vote, FON-03, P2).

---

### `fix(SEC-05, RGPD-01): django-axes n'enregistre plus l'adresse IP`

**Problème.** La page de confidentialité (P3) annonce que l'adresse IP n'est jamais écrite sur disque. django-axes l'enregistrait pourtant en base à chaque tentative de connexion à l'admin, et journalisait les connexions réussies.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| django-axes | `config/settings.py` | `AXES_CLIENT_IP_CALLABLE` renvoie `None` et `AXES_DISABLE_ACCESS_LOG` est activé. Le blocage se fait par identifiant : l'IP ne servait à rien. `axes.W006` est désactivé volontairement. |

**Tests.** Aucune IP enregistrée ; le verrouillage après 5 échecs reste vérifié par les tests existants.

---

### `test(audit): verifications_complementaires passe par _commun.setup`

**Problème.** Comme `fon10_regles_victoire.py`, le script chargeait `config.settings` sans clé secrète et plantait depuis SEC-03.

**Changements.** `audit/preuves/scripts/verifications_complementaires.py` initialise Django par `_commun.setup`, comme les autres preuves.

---

### `test(audit): adapter la mesure de coût à la nouvelle formulation des prompts`

**Problème.** Depuis QUAL-13 (P3), la ligne « Actions autorisées : [...] » est devenue « Action possible ce tour-ci, à indiquer dans "type" : ... ». Le faux LLM de `cout_mesure_partie.py` cherchait l'ancienne formulation : `IndexError` à chaque appel, rattrapée par le fournisseur, et des chiffres sans valeur.

**Changements.** `audit/preuves/scripts/cout_mesure_partie.py` lit la nouvelle ligne.

---

### `test(audit): la preuve FON-01 juge la valeur affichée, pas les appels`

**Problème.** `fon01_compteur_nuit.py` concluait toujours « FAILLE CONFIRMÉE » : il comptait les appels faits pendant la phase de la sorcière, qui ont forcément lieu, et appelait `verdict(True, …)` sans condition.

**Changements.** Le script vérifie ce que le compteur **affiche** au loup humain pendant chaque nuit.

**Mesures.** Avec la correction de P1 : nuit 1 [0], nuit 2 [4, 4, 4, 4, 4], soit `[non reproduit]`. Contre-épreuve avec l'ancien comportement : nuit 2 [6, 7, 8, 9, 10], faille détectée.

---

### `test(audit): adapter deux preuves aux corrections SEC-01 et SEC-03`

**Changements.**

| Preuve | Problème | Correction |
|---|---|---|
| `fon10_regles_victoire.py` | Chargeait `config.settings` sans clé et plantait depuis SEC-03 | Passe par `_commun.setup` |
| `sec01_fuite_websocket.py` | Depuis SEC-01, le serveur ferme le socket de l'ancien joueur : le script plantait au lieu de conclure | Conclut `[non reproduit]` et l'indique |

---

### `test(QUAL-03): invariants du moteur sur 300 parties aléatoires`

**Problème.** 98 % de couverture, mais aucun test ne vérifiait les règles sur des parties complètes avec des joueurs imprévisibles ([QUAL-03](RAPPORT_AUDIT.md#qual-03)).

**Changements.** `tests/engine/test_invariants.py` joue 300 parties complètes avec des joueurs « chaotiques » : réponses valides, cibles mortes, inexistantes ou soi-même, mauvais type d'action, contenu mal formé, absence de réponse. Après chaque nuit et chaque jour, il vérifie :
- la distribution : 2 loups, 1 sorcière, 3 villageois, un seul humain ;
- au plus 2 morts par nuit, morts annoncés égaux aux morts réels, jamais deux fois ;
- chaque potion sert au plus une fois ; le soin sauve la victime (sauf poison sur la même personne, permis par la spec) ; pas d'auto-soin ni d'auto-poison ; les loups ne visent jamais un loup ;
- un mort ne revient jamais et n'est jamais consulté ;
- au plus un éliminé par jour ; chaque vivant vote une fois, jamais contre lui-même ; pas de vote à deux (FON-10) ;
- le cloisonnement : salon et identité des loups, cible de la nuit et actions de nuit réservées aux bons rôles ;
- toute partie se termine en 10 manches, avec un vainqueur cohérent.

**Mesures.** 3 bugs injectés (soin ignoré, vote contre soi, victoire des loups à égalité) font échouer 139, 180 et 267 parties sur 300.

---

### `test(QUAL-11): stabiliser le test du thread de jeu arrêté`

**Problème.** Le test modifiait l'attribut `running` de la vraie session. Le thread d'une partie lancée par un test précédent pouvait le remettre à `False` en se terminant, et `/healthz/` répondait alors 200 : échec intermittent, 1 fois sur 9.

**Changements.** `game/tests/test_web.py` utilise une session factice.

---

### `fix(QUAL-10): démarrage à froid de l'offre gratuite documenté`

**Problème.** Mise en veille de l'offre gratuite : premier chargement lent et partie perdue au redémarrage, sans que personne ne soit prévenu ([QUAL-10](RAPPORT_AUDIT.md#qual-10)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Accueil | `game/templates/game/home.html` | Les joueurs sont prévenus : premier chargement jusqu'à une minute après une mise en veille, partie perdue au redémarrage. |
| Exploitation | `docs/exploitation.md`, `README.md` | Mise en veille, partie perdue, moment de déploiement et contrôle de santé. |

**Tests.** `HomeWarningTests::test_home_warns_about_the_cold_start`.

**Limites connues.** `docs/exploitation.md` affirme qu'un joueur actif empêche la mise en veille. On ne sait pas si une WebSocket ouverte compte comme du trafic pour Render : c'est à vérifier.

---

### `fix(QUAL-11): contrôle de santé /healthz/ qui vérifie le moteur`

**Problème.** `/` répondait 200 même si le thread de jeu était mort ([QUAL-11](RAPPORT_AUDIT.md#qual-11)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Vue | `game/views.py`, `game/urls.py` | `/healthz/` vérifie que le moteur sait créer une partie et, si une partie est en cours, que son thread est vivant ; 503 sinon, pour que Render redémarre le service. |
| Déploiement | `render.yaml`, `config/settings.py` | `healthCheckPath: /healthz/`, exempté de la redirection HTTPS : Render l'interroge directement en HTTP. |

**Tests.** `HealthCheckTests` (4 cas) ; pas de redirection HTTPS pour `/healthz/`.

---

### `fix(QUAL-06): README, .env.example et .gitignore complétés`

**Problème.** README, `.env.example` et `.gitignore` incomplets ([QUAL-06](RAPPORT_AUDIT.md#qual-06)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| README | `README.md` | Python 3.12, accès réseau requis par `tailwind build`, installation par `requirements-dev.txt`, tableau de toutes les variables, section « Limites connues ». |
| Variables | `.env.example` | Toutes les variables, sans la mention obsolète d'un test « sans clé OpenRouter ». |
| Fichiers ignorés | `.gitignore` | `.env.*` (sauf `.env.example`) et `*.sqlite3-journal`. |
| Prompt | `agents/prompts.py` | La docstring annonçait trois écarts et en listait cinq. |

---

### `fix(QUAL-09): export du suivi des coûts avant l'expiration de la base`

**Problème.** La base PostgreSQL gratuite est supprimée 30 jours après sa création, et rien n'organisait l'export ([QUAL-09](RAPPORT_AUDIT.md#qual-09)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Commande | `monitoring/management/commands/export_couts.py` | `manage.py export_couts` : CSV des coûts par partie et par manche, sur la sortie standard ou dans un fichier. |
| Procédure | `docs/exploitation.md`, `README.md` | Export CSV et `dumpdata` restaurable, recréation de la base, restauration ; accès à l'admin et coupe-circuit. |
| Fichiers ignorés | `.gitignore` | Exports `couts-*.csv` et `couts-*.json`. |

**Tests.** `monitoring/tests/test_export.py`.

---

### `fix(QUAL-05): clauses except, typage et session HTTP (partie hors session.py)`

**Problème.** Incohérences de code : `except` trompeur, typage faux, écriture d'un attribut privé, sessions HTTP jamais fermées ([QUAL-05](RAPPORT_AUDIT.md#qual-05)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Clauses `except` | `agents/provider.py` | L'erreur attendue vise `LLMProviderError` (Groq et OpenRouter), plus seulement `OpenRouterError`. Le `except Exception` de défense en profondeur journalise le bug, sans le prompt. |
| Typage | `agents/provider.py` | Protocole `CompletionClient` au lieu de l'annotation fausse `OpenRouterClient`. |
| Attribut privé | `agents/provider.py`, `game/providers.py` | `set_player_name()` remplace l'écriture de `_player_names` depuis `game/providers.py`. |
| Session HTTP | `agents/client.py` | Une session HTTP partagée, au lieu de deux nouvelles par partie, jamais fermées. |

**Tests.** 4 nouveaux tests dans `tests/agents/`. La boucle unique a suivi dans `8c36aaa`.

---

### `fix(COUT-04): coupe-circuit des appels IA modifiable dans l'admin`

**Problème.** Aucun moyen d'arrêter les appels aux IA sans redéployer ([COUT-04](RAPPORT_AUDIT.md#cout-04)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Modèle et admin | `monitoring/models.py`, `monitoring/admin.py`, `monitoring/migrations/0003_coupe_circuit_ia.py` | `AISwitch`, une seule ligne : case « appels IA autorisés » dans l'admin. |
| Lecture à chaud | `monitoring/killswitch.py` | Réglage relu au plus toutes les 5 s depuis le thread de jeu ; base injoignable : appels laissés autorisés et erreur journalisée ; cache vidé à l'enregistrement dans l'admin. |
| Bascule | `game/providers.py` | `KillSwitchProvider` vérifie le réglage avant chaque appel et bascule sur l'IA scriptée quand il est coupé, partie en cours comprise. |

**Tests.** `monitoring/tests/test_killswitch.py` (5 cas).

---

### `fix(SEC-09): versions des dépendances figées et veille Dependabot`

**Problème.** Dépendances non figées, aucune veille des vulnérabilités ([SEC-09](RAPPORT_AUDIT.md#sec-09)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Versions figées | `requirements.lock`, `requirements.txt`, `render.yaml` | Versions exactes et empreintes de toutes les dépendances (`uv pip compile`, Python 3.12), installées par Render avec `--require-hashes`. |
| CI | `.github/workflows/ci.yml` | `pip-audit` sur `requirements.lock` et contrôle que le fichier est à jour. |
| Veille | `.github/dependabot.yml` | Mises à jour hebdomadaires pip et GitHub Actions. |

**Tests.** Installation vérifiée sur un environnement Python 3.12 neuf.

---

### `fix(SEC-05): admin protégé (mots de passe, blocage des tentatives, URL)`

**Problème.** Admin : mot de passe « 1 » accepté, tentatives illimitées, adresse par défaut ([SEC-05](RAPPORT_AUDIT.md#sec-05)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Mots de passe | `config/settings.py`, `monitoring/management/commands/ensure_admin.py` | `AUTH_PASSWORD_VALIDATORS` : 12 caractères minimum, mots de passe courants et entièrement numériques refusés. `ensure_admin` valide le mot de passe et fait échouer le build au lieu de créer un compte devinable. |
| Tentatives | `config/settings.py`, `requirements.txt` | django-axes : 5 échecs bloquent le compte 1 h (429). Blocage par identifiant, pas par IP, car l'IP n'est pas fiable derrière le proxy de Render. |
| Adresse | `config/urls.py`, `config/checks.py`, `monitoring/apps.py`, `render.yaml` | Adresse de l'admin lue dans `DJANGO_ADMIN_URL` ; `check --deploy` signale l'adresse par défaut (`config.W001`). |
| Tests rapides | `config/settings_test.py`, `.github/workflows/ci.yml` | Hachage MD5 pour les tests ; CI sur `config.settings_test`. |

**Tests.** `monitoring/tests/test_admin.py` (mot de passe faible, blocage), `tests/test_settings.py` (adresse, `config.W001`). Preuve `sec05_*` : `[non reproduit]` sur les deux points.

**À faire sur Render** (noté dans le commit) : renseigner `DJANGO_ADMIN_URL` et un mot de passe admin d'au moins 12 caractères avant le prochain déploiement.

---

### `fix(SEC-04): normaliser les pseudos et refuser les noms réservés contournés`

**Problème.** Pseudos réservés contournables (« Narrateur. », `а` cyrillique, « ia_2 ») : usurpation du narrateur dans le prompt des IA, confusion avec un identifiant ([SEC-04](RAPPORT_AUDIT.md#sec-04)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Normalisation | `game/views.py` | Comparaison sur une forme normalisée (NFKC, sans accents ni casse, lettres et chiffres seulement) : « Narrateur. », « Inès » et « NARRA-TEUR » sont refusés comme « Narrateur » et « Ines ». |
| Identifiants internes | `game/views.py` | « human » et « ia_N » interdits sous toutes leurs formes (« IA 3 », « Hu-man »). |
| Liste blanche | `game/views.py`, `game/templates/game/home.html` | Lettres latines accentuées, chiffres, espace, apostrophe, tiret. Cyrillique, chevrons et emoji refusés, avec un message dédié sur l'accueil. |
| Preuves | `audit/preuves/scripts/_commun.py`, `sec04_pseudos_reserves.py` | Réglages de test ; verdict fondé sur ce que l'accueil accepte réellement. |

**Tests.** 4 nouveaux tests dans `game/tests/test_web.py`. Preuve `sec04_*` : `[non reproduit]`.

---

### `fix(SEC-06): réglages HTTPS hors DEBUG et politique de sécurité du contenu`

**Problème.** Cookies sans `Secure`, ni HSTS ni CSP ; 4 avertissements de `check --deploy` ([SEC-06](RAPPORT_AUDIT.md#sec-06)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| HTTPS | `config/settings.py` | Hors DEBUG : `SECURE_PROXY_SSL_HEADER` (`X-Forwarded-Proto` de Render), redirection HTTPS, cookies de session et CSRF `Secure`, HSTS d'1 h (`SECURE_HSTS_SECONDS` pour l'allonger) avec sous-domaines. |
| CSP | `config/csp.py` | `Content-Security-Policy` stricte (`default-src 'self'`, aucun script ni style en ligne) sur toutes les réponses. |
| Confirmation d'abandon | `game/static/game/play.js`, `game/templates/game/play.html` | Le `confirm()` passe de l'attribut `onsubmit` à `play.js` (`data-confirm`), sinon la CSP le bloquerait. |
| Hôtes | `config/settings.py`, `config/settings_test.py` | « testserver » retiré d'`ALLOWED_HOSTS` en production, gardé dans les réglages de test. |

**Tests et mesures.** `tests/test_settings.py`, `SecurityHeadersTests`. `check --deploy` : 4 avertissements → 0. `security.W021` (preload HSTS) est désactivé volontairement : impossible sur un sous-domaine `onrender.com`.

---

### `fix(SEC-03): refuser de démarrer sans DJANGO_SECRET_KEY hors DEBUG`

**Problème.** La clé de repli « change-me-xxxx… » était publique : sans la variable, un déploiement acceptait des cookies de session fabriqués par n'importe qui ([SEC-03](RAPPORT_AUDIT.md#sec-03)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Réglages | `config/settings.py` | `ImproperlyConfigured` sans `DJANGO_SECRET_KEY` hors DEBUG. |
| Tests et preuves | `config/settings_test.py`, `pytest.ini`, `audit/preuves/scripts/_commun.py`, `sec03_cle_secrete_par_defaut.py` | Clé jetable pour les tests et les preuves. |

**Tests.** `tests/test_settings.py` (3 cas). Preuve `sec03_*` : `[non reproduit]`.

**Effet de bord.** Plusieurs preuves chargeaient `config.settings` sans clé et ont planté ensuite ; elles ont été adaptées (`04ec971`, `3d83e6b`).

---

### `fix(QUAL-04): intégration continue GitHub (tests, ruff, pip-audit, gitleaks)`

**Problème.** Ni intégration continue, ni linter, ni détection de secrets ([QUAL-04](RAPPORT_AUDIT.md#qual-04)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| CI | `.github/workflows/ci.yml` | À chaque push sur `main` et `dev`, et à chaque pull request : `ruff`, `makemigrations --check`, `pytest`, `pip-audit` et `gitleaks` sur tout l'historique. |
| Lint | `ruff.toml` | Règles E4, E7, E9, F et B ; deux remarques connues ignorées par fichier en attendant FON-06 (P3) et QUAL-05. |
| Test | `tests/engine/test_engine_full_game.py` | Variable inutilisée retirée. |

---

### `fix(QUAL-03): lanceur de tests unique avec pytest-django`

**Problème.** `pytest` seul ignorait 64 tests ; un test dépendant du temps était instable ([QUAL-03](RAPPORT_AUDIT.md#qual-03)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Lanceur | `pytest.ini`, `README.md` | `pytest` lance les 259 tests (`tests/`, `game/tests/`, `monitoring/tests/`) au lieu de 195 ; pytest-django configure Django et la base de test. |
| Dépendances | `requirements-dev.txt` | Revient à la racine (déplacé par erreur dans `monitoring/`) et ajoute pytest-django, ruff et pip-audit. |
| Test instable | `game/tests/test_web.py` | `test_owner_receives_state_and_can_answer` : débat d'1 s et échéance de 60 s (une partie de 10 manches dépassait les 30 s sous charge). |

