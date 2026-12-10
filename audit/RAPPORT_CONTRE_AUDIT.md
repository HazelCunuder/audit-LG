# Contre-audit du prototype Loup-Garou — après les corrections des jours 2 et 3

**Client** : Studio Lanterne · **Date** : 10 décembre 2026 · **Version auditée** : branche `dev`, commit `3178845` (corrections P1 à P4 fusionnées)
**Référence** : [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) (commit `94ab311`), [`SUIVI_CORRECTIFS_P2.md`](SUIVI_CORRECTIFS_P2.md)

---

## 1. Résumé

Les corrections ont nettement amélioré le prototype. Sur les **51 constats** du premier audit :

| Statut | Nombre | Constats |
|---|---|---|
| ✅ Corrigé | **35** | dont les 2 critiques de sécurité (SEC-01, SEC-02 pour sa partie « partie fantôme ») et les 3 constats critiques ou hauts sur les coûts (COUT-01, COUT-02, COUT-03) |
| 🟡 Partiel | **13** | SEC-02, SEC-04, SEC-05, SEC-07, PERF-01, FON-01, FON-02, FON-04, RGPD-01, QUAL-01, QUAL-03, QUAL-11, QUAL-19 |
| 🔴 Régression | **1** | QUAL-04 : l'intégration continue échoue |
| ⚪ Non corrigé | **2** | QUAL-02 (multi-parties) et QUAL-16 (licence), tous deux en attente d'une décision du studio |

Les trois constats ajoutés par l'équipe pendant la reprise (COUT-06, FON-11, FON-12) sont confirmés et pas encore traités.

Le contre-audit relève **18 nouveaux constats**, la plupart introduits ou révélés par les corrections. Quatre sont à traiter **avant une mise en production** :

1. 🟠 **SEC-10** — Sur Render, la limite « 3 parties par heure et par adresse IP » s'applique en réalité **à tout le site** : trois parties lancées par n'importe qui bloquent tous les autres visiteurs pendant une heure.
2. 🟣 **QUAL-20** — La suite de tests échoue dans les conditions de la CI (3 échecs systématiques et 1 test instable) : la CI ne protège plus contre les régressions.
3. 🟣 **RGPD-06** — La page de confidentialité est redevenue inexacte : le pseudo du joueur et les adresses IP arrivent dans les journaux, et les adresses IP sont gardées au-delà de l'heure annoncée.
4. 🟣 **FON-13** — La durée de la phase « Nuit — la sorcière » révèle encore au joueur loup combien de potions il reste à la sorcière : c'est la fuite de FON-01 par un autre canal.

**Points vérifiés et solides** :
- aucun secret dans le dépôt ni dans les 206 commits de l'historique ;
- 896 tests (contre 259), couvrant 98,2 % des lignes et 93,2 % des branches ;
- `ruff` sans erreur, aucune vulnérabilité connue dans les dépendances, fichier de versions figées reproductible octet pour octet ;
- aucune perte de code dans les résolutions de conflits de fusion, aucun interblocage possible entre les verrous de la session ;
- pas de fuite du salon des loups ni des rôles dans le contexte envoyé aux IA.

Le plan de correction (§ 7) représente **environ 3 h 30** avant mise en production, puis environ 11 h pour le reste.

---

## 2. Méthode

- **Périmètre** : tout le dépôt au commit `3178845`, dans une copie de travail séparée, **sans modifier le code**.
- **Vérification de chaque constat** :
  - lecture du correctif (`git show`) ;
  - rejeu de la preuve d'origine, dans sa version d'origine (`git show 94ab311:…`) si l'équipe l'avait modifiée ;
  - tentatives de contournement : variantes de l'attaque, cas limites, interactions entre les correctifs de blocs différents.
- **Relecture indépendante** de l'ensemble des changements et des commits de fusion, menée sans lire les rapports d'audit, pour éviter d'être influencé par le premier audit.
- **Outillage** :
  - `pytest` lancé 3 fois comme en CI (`config.settings_test`, `FAKE_AI=1`, sans fichier `.env`) ;
  - `coverage --branch`, `ruff`, `makemigrations --check`, `pip-audit`, `check --deploy` avec les réglages de production ;
  - recherche de secrets dans tout l'historique git ;
  - campagne de mutation ;
  - parties complètes dans Chromium (Playwright, 390, 1024 et 1280 px, réglages de développement **et** de production avec CSP), axe-core.
- **Aucun appel** aux API Groq ou OpenRouter : uniquement des faux clients et des sessions HTTP simulées, derrière un proxy invalide pour garantir qu'aucune requête ne parte. **Aucune requête** vers le site de production.
- **Critère** : un constat n'est retenu que s'il est reproduit par exécution. Les rares éléments vérifiés par simple lecture sont signalés comme tels.
- **Preuves** : scripts dans [`preuves/contre_audit/scripts/`](preuves/contre_audit/scripts/), à lancer depuis la racine du dépôt (voir le [README](preuves/contre_audit/README.md)).

---

## 3. Mesures

| Mesure | Premier audit (`94ab311`) | Contre-audit (`3178845`) |
|---|---|---|
| Tests | 259 | **896** |
| Résultat en conditions CI | vert | **3 échecs systématiques et 1 test instable** (QUAL-20) |
| Durée de la suite | — | environ 20 s |
| Couverture lignes / branches | 98 % / 97 % (méthode des branches non documentée) | **98,2 % / 93,2 %** |
| `ruff check .` | — | aucune erreur |
| `pip-audit` sur `requirements.lock` | — | aucune vulnérabilité connue |
| Migrations manquantes | — | aucune |
| Secrets dans l'historique | aucun | aucun (206 commits) |
| Appels LLM par partie (IA scriptée, 20 parties) | 79 | **23** (max 34, pire cas adverse 37) |
| Jetons par appel au jour 8 (historique) | 3 968 | **1 498** |
| Durée d'un vote en panne totale des fournisseurs | 2 400 s | **40 s** |

---

## 4. Statut des 51 constats du premier audit

Les preuves « avant / après » sont résumées. Le détail des commandes figure dans les scripts cités.

### Sécurité

| ID | Statut | Vérification |
|---|---|---|
| SEC-01 | ✅ Corrigé | `sec01_fuite_websocket.py` : « FAILLE CONFIRMÉE » → « non reproduit ». Six variantes testées (onglet resté ouvert, `request_id` d'un autre joueur, nouvel onglet, relance) : toutes refusées. |
| SEC-02 | 🟡 Partiel | La partie fantôme est bien abandonnée (minuteur, 45 min maximum, 3 délais manqués). **Mais la limite par IP est inopérante en production** : voir SEC-10. |
| SEC-03 | ✅ Corrigé | Refus de démarrer sans `DJANGO_SECRET_KEY` hors DEBUG. Réserve : une clé `" "` ou `"a"` est acceptée (SEC-13). |
| SEC-04 | 🟡 Partiel | Les 6 contournements d'origine sont refusés (Unicode, casse, ponctuation, `ia01`…). Mais `Le Narrateur`, `Narratrice`, `Maître du jeu`, `MJ` et `humain` sont acceptés, et le préfixe distinguant l'auteur humain dans le prompt (point 4 de la recommandation) n'a pas été fait. |
| SEC-05 | 🟡 Partiel | Validateurs, django-axes et URL d'admin réglable fonctionnent. Mais un compte admin créé **avant** le correctif n'est jamais revérifié (SEC-12), et le blocage par identifiant permet de fermer l'admin à distance (SEC-11). |
| SEC-06 | ✅ Corrigé | `check --deploy` : 4 avertissements → aucun. HTTPS, HSTS, CSP stricte et cookies `Secure` vérifiés sur un serveur lancé en réglages de production. |
| SEC-07 | 🟡 Partiel | Filtre et clause d'usage en place (chat, pseudo, réponses des IA). Mais `sale-arabe`, `sale_arabe` ou un espace invisible suffisent à le contourner : la normalisation ne retire ni la ponctuation ni les caractères invisibles (`agents/moderation.py:29-32`). |
| SEC-08 | ✅ Corrigé | 12 types de trames malformées : erreur propre à chaque fois, connexion conservée. |
| SEC-09 | ✅ Corrigé (réserves) | Versions figées avec empreintes, Dependabot configuré. Réserves sur la veille : SEC-14. |
| QUAL-02 | ⚪ Non corrigé | Hors reprise, décision du studio. Seul le groupe WebSocket par partie a été fait (via SEC-01). |

### Coûts, performance et IA

| ID | Statut | Vérification |
|---|---|---|
| COUT-01 | ✅ Corrigé | `cout01_debat_sans_plafond.py` : 301 appels et 1,54 M jetons → 10 appels et 11,9 k jetons. La rotation des orateurs (FON-07) a survécu au plafond. Réserve : le budget se contourne si le fournisseur ne renvoie pas de champ `usage` (COUT-07). |
| COUT-02 | ✅ Corrigé | Message d'IA de 10 000 car. → 496 car. Limites de sortie envoyées à Groq et OpenRouter. |
| COUT-03 | ✅ Corrigé (réserve) | Historique au jour 8 : 3 968 → 1 498 jetons. Réserve : avec des messages de 500 car. partout, un appel monte à 3 769 jetons, au-dessus de l'objectif de 2 500. `my_night_actions` (FON-08) a survécu à la fenêtre d'historique. |
| COUT-04 | ✅ Corrigé | Le coupe-circuit est relu à chaque tour et agit aussi sur une partie en cours. Le joueur n'en est pas prévenu (IA-03). |
| COUT-05 | ✅ Corrigé | Clé absente, vide ou faite d'espaces : 0 requête envoyée. Les tests du correctif dépendent toutefois du `.env` local (QUAL-20). |
| PERF-01 | 🟡 Partiel | En panne totale : 2 400 s → 40 s par vote. Mais l'échéance de 20 s porte sur chaque appel, pas sur le tour entier : un vote d'IA prend 39 s, 78 s par loup dans le pire cas. Un serveur qui répond goutte à goutte tient 40 s, car le délai de `requests` porte sur chaque lecture. |
| FON-02 | 🟡 Partiel | Le salon des loups n'est plus envoyé aux IA le jour (vérifié). Mais le filtre de sortie laisse passer **11 paraphrases sur 13**, par exemple « Baptiste est aussi un loup-garou », car le prompt de jour rappelle toujours « Tes alliés loups : … ». Le filtre agit aussi pendant le vote, où il est inutile et nuisible (FON-14). |
| FON-03 | ✅ Corrigé | 1 appel sans relance → 2 appels par votant ; « Sarah » et « ia_X (Sarah) » sont ramenés à l'identifiant ; pas de relance infinie. |
| FON-05 | ✅ Corrigé | 3 formats rejetés à tort → acceptés. Réserve : un objet JSON *cité* dans le texte est pris pour la réponse (FON-16). |
| FON-09 | ✅ Corrigé | `fon09_regles_revelation.py` : 9 combinaisons contradictoires sur 15 → 0. Les consignes QUAL-13 et QUAL-19 sont toujours présentes. |
| IA-01 | ✅ Corrigé | Annonce : 0 vote d'office signalé sur 6 → 6 sur 6. |
| IA-02 | ✅ Corrigé | 12 messages d'IA sur 12 portent 🤖 dans le navigateur, sous la CSP de production. |

### RGPD, règles du jeu et interface

| ID | Statut | Vérification |
|---|---|---|
| RGPD-01 | 🟡 Partiel | Les 4 points d'origine et la date sont corrigés, et la page suit les effacements de RGPD-04. De **nouvelles** affirmations sont inexactes : voir RGPD-06. |
| RGPD-02 | ✅ Corrigé | `check --deploy` sans coordonnées : 3 × `game.E001`, build bloqué ; avec les coordonnées : aucune erreur. Coordonnées de l'hébergeur vérifiées sur render.com/terms. |
| RGPD-03 | ✅ Corrigé (réserve) | Requête réelle : `provider.data_collection = deny`, routeurs `openrouter/free` et `openrouter/auto` écartés. Réserve : les clauses contractuelles types restent à confirmer pour OpenRouter, dont l'accord de traitement (DPA) n'est signé qu'avec les clients « entreprise ». |
| RGPD-04 | ✅ Corrigé | `rgpd04_conservation.py` : pseudo et messages encore en mémoire après abandon → effacés. Propriétaire effacé. 9 tests de purge. |
| RGPD-05 | ✅ Corrigé | « Réservé aux 15 ans et plus » affiché sur l'accueil et sur la page de confidentialité. |
| FON-01 | 🟡 Partiel | Le compteur ne bouge plus la nuit (`fon01_compteur_nuit.py` : « avance de 1 / 2 » → valeur figée). Mais la **durée** de la phase sorcière trahit toujours les potions restantes (FON-13). |
| FON-04 | 🟡 Partiel | Le tour humain est bien borné par le temps restant. Pas le tour d'une IA : un débat annoncé à 2,5 s dure 4,0 s, et jusqu'à 20 à 40 s de plus avec un vrai LLM. |
| FON-06 | ✅ Corrigé | Sur 300 parties, chaque prénom reçoit les 5 personnalités. |
| FON-07 | ✅ Corrigé | Sur 200 parties, l'humain n'ouvre jamais le débat des jours 1 et 2 ; il l'ouvre 14 fois sur 40 au jour 3, par rotation. |
| FON-08 | ✅ Corrigé | 370 contextes de jour de la sorcière IA contiennent ses actions de nuit. |
| FON-10 | ✅ Corrigé | « Tous morts » donne une victoire du village avec annonce ; à 1 contre 1, aucun appel. Défaut d'affichage associé : voir FON-15. |
| QUAL-07 | ✅ Corrigé | Contraste 4,35:1 → 5,09:1, mesuré dans le navigateur. axe-core : 0 violation sur l'accueil, la confidentialité et les mentions légales. |
| QUAL-08 | ✅ Corrigé | Libellés qui débordent : 3/4 à 1024 px → 0/4 de 390 à 1280 px. |
| QUAL-12 | ✅ Corrigé | À 390 px, « Maximilienne Durand (toi) » n'est plus tronqué. |
| QUAL-13 | ✅ Corrigé | Actions décrites en français, plus de liste Python dans le prompt. Reste « ton allié loup » dans l'avertissement de jour quand l'allié est mort (`agents/provider.py:281`). |
| QUAL-15 | ✅ Corrigé | Source unique `GENRES` dans `engine/roster.py`. |
| QUAL-17 | ✅ Corrigé | Pages 404 et 500 du jeu en production, sans violation de la CSP. Les pages 400 et 403 (CSRF) restent celles de Django (QUAL-25). |
| QUAL-19 | 🟡 Partiel | La consigne est en place, mais sa fréquence n'est pas mesurable : rien n'est journalisé pour le faire. |

### Qualité, tests et exploitation

| ID | Statut | Vérification |
|---|---|---|
| QUAL-01 | 🟡 Partiel | La mort du thread de jeu est visible : annonce dans le fil, `ERROR` avec la trace complète. Mais il n'y a pas de configuration `LOGGING` propre au projet (on dépend du réglage par défaut de Daphne), les échecs HTTP des fournisseurs ne sont ni journalisés ni qualifiés, et le pseudo apparaît dans un journal (RGPD-06). |
| QUAL-03 | 🟡 Partiel | Lanceur unique et invariants sur 300 parties. Mais le script de preuve de mutation est cassé depuis la fusion (QUAL-22). Une version adaptée tue 15 mutants sur 15. |
| QUAL-04 | 🔴 Régression | La CI existe (tests, ruff, pip-audit, gitleaks), mais son job de tests échoue (QUAL-20). Les exécutions GitHub n'ont pas pu être consultées : l'échec est déduit d'une reproduction à l'identique. |
| QUAL-05 | ✅ Corrigé | Une seule boucle de partie. Restent deux `except Exception: pass` muets (QUAL-23). |
| QUAL-06 | ✅ Corrigé | README, `.env.example` et `.gitignore` complétés. Écarts apparus depuis : QUAL-24. |
| QUAL-09 | ✅ Corrigé | `manage.py export_couts` et `dumpdata` testés sur une base SQLite. |
| QUAL-10 | ✅ Corrigé | Démarrage à froid documenté, cohérent avec la documentation de Render. |
| QUAL-11 | 🟡 Partiel | `/healthz/` répond 200 même quand le thread de jeu est bloqué, et la documentation promet un 503 qui n'arrive jamais (QUAL-21). |
| QUAL-14 | ✅ Corrigé | `report()` supprimé. L'équipe a eu raison de garder `django.contrib.messages`, que l'admin exige : sans lui, 3 erreurs `admin.E4xx`. |
| QUAL-16 | ⚪ Non corrigé | Pas de `LICENSE`. Décision du studio. |
| QUAL-18 | ✅ Corrigé | Diffusion sur événement : délai moyen de 63 à 71 ms, 0 message perdu. |

---

## 5. Nouveaux constats

Gravité : 🔴 critique · 🟠 haute · 🟣 majeure · 🔵 mineure · ⚪ pas urgente. Les scripts sont dans `audit/preuves/contre_audit/scripts/` et se lancent depuis la racine avec `FAKE_AI=1 DJANGO_SETTINGS_MODULE=config.settings_test`.

### 🟠 SEC-10 — La limite de parties par IP bloque tout le site sur Render
- **Où** : `render.yaml:15` (Daphne sans `--proxy-headers`), `game/views.py:59-62` (lecture de `REMOTE_ADDR`), `game/session.py:120-146`.
- **Constat** : derrière le proxy de Render, toutes les requêtes portent l'adresse du proxy. Trois parties lancées par n'importe qui dans l'heure renvoient tous les autres visiteurs vers `?erreur=limite`. Activer `--proxy-headers` tel quel ne suffit pas : Daphne retient alors la valeur la plus **à gauche** de `X-Forwarded-For`, que le client choisit lui-même.
- **Preuve** : `securite/sec02_ip.sh <port>` contre un Daphne local lancé comme dans `render.yaml`. Sans l'option, visiteurs 1 à 3 → `/jouer/`, visiteur 4 → `/?erreur=limite`. Avec l'option, un attaquant enchaîne 5 parties sur 5 en changeant l'adresse de gauche. Même résultat avec `revue/ip_limit.py`.
- **Aggravant** : le dictionnaire des adresses ne se vide que lorsqu'une adresse revient (voir RGPD-06). `MAX_GAMES_PER_IP_PER_HOUR` n'est pas réglable par variable d'environnement.
- **Recommandation** : dans `_client_ip`, lire l'entrée la plus **à droite** de `X-Forwarded-For`, celle ajoutée par Render. Purger toutes les entrées expirées à chaque appel, et ajouter un test qui simule le proxy.
- **Estimation** : 1 h.

### 🟣 QUAL-20 — La suite de tests échoue en conditions CI
- **Où** : `game/tests/test_providers.py:372-384` et `:425-431`, `agents/client.py:243-245`, `game/tests/test_session.py:390`, `tests/test_settings.py:60-70`.
- **Constat** :
  - Trois tests de COUT-05 ne passent que si le `.env` local définit `OPENROUTER_MODELS`. Depuis RGPD-03, OpenRouter n'a plus de modèle par défaut, et la CI (`ci.yml`) ne définit pas cette variable.
  - `LoggingTests::test_automatic_abandon_reason_is_logged` échoue une fois sur trois à six : si l'humain, tiré au sort, meurt la première nuit, la partie finit avant l'abandon attendu.
  - `test_check_deploy_has_no_security_warning` dépend de `FAKE_AI` hérité de l'environnement.
- **Preuve** : `env -u OPENROUTER_MODELS FAKE_AI=1 DJANGO_SETTINGS_MODULE=config.settings_test pytest -q` → `3 failed, 893 passed`. Avec `OPENROUTER_MODELS=x/free`, tout passe, sauf l'échec intermittent.
- **Effet secondaire** : avec une clé OpenRouter mais sans modèle, `game.E002` affirme à tort que « les clés sont vides ».
- **Recommandation** :
  - fixer `OPENROUTER_MODELS` dans les `mock.patch.dict` des tests ;
  - imposer `human_role` et un délai non nul dans le test de journal ;
  - ajouter `FAKE_AI` à l'environnement du test de réglages ;
  - distinguer « clé absente » et « aucun modèle » dans le message ;
  - consulter l'historique de la CI sur GitHub.
- **Estimation** : 30 min.

### 🟣 RGPD-06 — La page de confidentialité ne correspond plus aux traitements réels
- **Où** : `game/templates/game/privacy.html:14, 35-37, 51, 62`, `legal.html:39`, `agents/provider.py:409-410`, `render.yaml:15`, `game/session.py:127-146`, `config/settings.py:90-98`.
- **Affirmations devenues inexactes** :
  1. « Journaux… sans pseudo, message ni adresse IP » est faux sur trois points :
     - depuis FON-03, la cible brute choisie par une IA est journalisée, et c'est souvent le pseudo du joueur. Preuve : `rgpd_interface/log_pseudo.py` → `WARNING agents.provider: Cible « Camille Martin » de Amaury ramenée à l'identifiant human` ;
     - Daphne écrit un journal d'accès avec l'adresse IP pour chaque requête ;
     - le « début » de partie annoncé n'est jamais journalisé.
  2. « Adresse IP : 1 heure en mémoire, puis oubliée » est faux : une adresse qui ne revient pas reste jusqu'au redémarrage du serveur. Preuve : `rgpd_interface/ip_retention.py` → `adresses en mémoire 3 h après : ['198.51.100.23', '203.0.113.9']`.
  3. « La base de données garde seulement des compteurs de coût » est faux : la table `axes_accessattempt` de django-axes (SEC-05) garde l'identifiant saisi, le navigateur et l'heure de chaque échec de connexion à l'admin. Elle n'est nettoyée qu'au prochain échec.
  4. La liste de ce qui est envoyé aux fournisseurs d'IA est incomplète : y manquent les votes du joueur, ses propositions de victime s'il est loup, et la cible transmise à la sorcière IA.
  5. « L'éditeur peut interrompre une partie » (`legal.html:39`) : aucun outil ne le permet.
- **Recommandation** :
  - ne journaliser que l'identifiant résolu ;
  - lancer Daphne avec `--access-log /dev/null` ;
  - purger les adresses IP expirées ;
  - déclarer et purger les tentatives de connexion à l'admin ;
  - compléter la liste des données envoyées et retirer les deux affirmations sans fondement ;
  - ajouter un test qui interdit tout pseudo dans les journaux.
- **Estimation** : 1 h.

### 🟣 FON-13 — La durée de la phase sorcière révèle les potions restantes
- **Où** : `engine/night.py:196-211` (un appel d'IA par potion non utilisée), `game/providers.py:225`.
- **Constat** : la phase « Nuit — la sorcière » dure 0, 1 ou 2 appels d'IA selon les potions qui restent. Avec de vrais modèles, cela fait 0 s contre 1 à 20 s par appel : un joueur loup sait si la sorcière vit encore et ce qu'il lui reste. L'indicateur « IA injoignables » n'est pas non plus masqué la nuit.
- **Preuve** : `rgpd_interface/fon01_duree.py` → durées affichées de 0,3 s, 0,8 s et 1,3 s, soit exactement 0, 1 ou 2 appels. Même mesure avec `revue/witch_timing.py`.
- **Recommandation** : donner une durée constante à la phase, en la complétant jusqu'à une durée fixe, même si la sorcière est morte. Masquer `ai_down` la nuit. Ajouter un test.
- **Estimation** : 45 min.

### 🔵 FON-14 — La relance anti-fuite fait perdre des votes valides
- **Où** : `agents/provider.py:71` (`DAY_PHASES` inclut le vote) et `:418-429`.
- **Constat** : au vote, un loup IA qui vote correctement mais écrit un message jugé révélateur est relancé, alors que les messages de vote ne sont jamais publiés. Si la relance échoue, le vote valide est perdu et remplacé par un vote d'office. Chaque relance repart aussi avec un nouveau délai de 20 s.
- **Preuve** : `revue/wolf_retry_vote.py` → `réponse du loup au vote : None | appels LLM : 2`.
- **Recommandation** : filtrer seulement pendant le débat. En cas d'échec de la relance, garder l'action avec `message=None`.
- **Estimation** : 15 min.

### 🔵 SEC-11 — L'admin peut être fermée à distance
- **Où** : `config/settings.py:83-92` (django-axes bloque par identifiant seul).
- **Preuve** : `securite/sec05_variantes.py` → 5 mauvais mots de passe sur `admin` donnent `[200, 200, 200, 200, 429]`, puis le **bon** mot de passe donne 429 pendant une heure.
- **Recommandation** : combiner identifiant et vraie adresse IP une fois SEC-10 corrigé, ou appliquer un délai progressif. Documenter le déblocage (`axes_reset_username`).
- **Estimation** : 30 min.

### 🔵 SEC-12 — Un compte admin créé avant le correctif n'est jamais revérifié
- **Où** : `monitoring/management/commands/ensure_admin.py:27-29`. `docs/exploitation.md:9` affirme à tort qu'un mot de passe faible fait échouer le build.
- **Preuve** : `securite/sec05_compte_existant.py` → « admin ouvert avec le mot de passe « 1 » après un build réussi : True ».
- **Recommandation** : **changer dès maintenant le mot de passe de l'admin de production**, dont la base existait avant le correctif. Faire échouer `ensure_admin` si le mot de passe configuré ne passe pas les validateurs. Corriger la documentation.
- **Estimation** : 20 min.

### 🔵 IA-03 — Le coupe-circuit fait jouer l'IA scriptée sans prévenir le joueur
- **Où** : `game/providers.py:390-401`. Aucun indicateur dans l'état envoyé au navigateur.
- **Constat** (vérifié par lecture) : une fois le coupe-circuit actif, des votes et des phrases tirés au hasard s'affichent comme des décisions de modèles de langage, sans la mention « (vote par défaut) ». La page de confidentialité affirme pourtant que les messages sont « générés par des modèles de langage ».
- **Recommandation** : bandeau « IA en mode dégradé », et marquer ces votes comme votes par défaut.
- **Estimation** : 30 min.

### 🔵 QUAL-21 — `/healthz/` ne détecte en pratique aucune panne du jeu
- **Où** : `game/views.py:153-155`, `docs/exploitation.md`.
- **Preuve** : `qualite/qual11_thread_bloque.py` → thread de jeu bloqué : `200 {"partie_en_cours": true, "problemes": []}`.
- **Recommandation** : horodater la dernière progression de la partie, répondre 503 si elle est trop ancienne alors qu'une partie tourne, et corriger la documentation.
- **Estimation** : 1 h.

### 🔵 QUAL-22 — Le script de preuve des mutations est cassé
- **Où** : `audit/preuves/scripts/qual03_tests_mutation.py:21, 27, 37`.
- **Constat** :
  - Les lignes visées par les mutants M04 et M14 ont été réécrites par P2.
  - Le script ne vérifie pas que la suite passe *sans* mutant : avec une suite rouge (QUAL-20), chaque mutant compterait comme « tué ».
  - La copie de travail inclut le `.env` et reste dans `/tmp` si le script plante.
- **Preuve** : `python audit/preuves/scripts/qual03_tests_mutation.py` → `AssertionError: ('M04', …)`. La version adaptée `qualite/qual03_adapte.py` tue 15 mutants sur 15.
- **Recommandation** : mettre à jour M04 et M14, contrôler la suite sans mutant, exclure `.env`, nettoyer avec `try/finally`.
- **Estimation** : 20 min.

### 🔵 FON-11 et COUT-06 (constats de l'équipe, confirmés)
- **COUT-06** (🟣) : aucun budget quotidien global. Une même adresse IP peut lancer 72 parties par jour, soit 1 650 à 2 100 appels, pour environ 3 000 requêtes quotidiennes disponibles chez Groq. **1 h.**
- **FON-11** (🔵) : les IA savent qui est l'humain. Le prompt annonce « un joueur humain », et l'identifiant `human` apparaît dans chaque prompt. Preuve : `ia_couts/fon11_fon12.py`. **1 h.**

### ⚪ Constats pas urgents

| ID | Constat | Preuve | Estimation |
|---|---|---|---|
| FON-15 | Libellés de phase incohérents : pendant le jour sans vote à deux joueurs, l'écran affiche « Nuit — la sorcière » (le raccourci de FON-10 sort avant de changer de phase, `engine/engine.py:113-122`) ; « Jour — vote · tour N+1 » pendant « La nuit tombe » ; « tour » désigne à la fois la manche et le tour de parole ; titre de fin « Le Village gagnent ! » (`play.js:239`). | `rgpd_interface/fon10.py`, captures | 25 min |
| FON-12 | Fragments de personnalité au masculin envoyés aux IA féminines (constat de l'équipe, confirmé : 10 combinaisons sur 10). | `ia_couts/fon11_fon12.py` | 30 min |
| FON-16 | Robustesse des réponses d'IA : un objet JSON *cité* dans le texte est pris pour la réponse (`agents/schema.py:96-110`) ; un message coupé à 500 car. peut en faire 660 une fois les identifiants remplacés par les pseudos. | `ia_couts/divers.py` | 40 min |
| COUT-07 | Le budget de jetons est contourné par une réponse sans champ `usage` ou avec un `usage` non entier. Impact limité par le plafond de tours (37 appels au pire). | `ia_couts/pire_partie.py sans_usage 20 20000` | 30 min |
| SEC-13 | Une clé secrète `" "` ou `"a"` est acceptée hors DEBUG (avertissement W009 non bloquant). | `check --deploy --fail-level ERROR` → code 0 | 10 min |
| SEC-14 | Veille des dépendances incomplète : pip-audit sans exécution planifiée, outils de développement (`pytest`, `ruff`, `pip-audit`) sans version figée en CI. | lecture de `ci.yml` et `requirements-dev.txt` | 40 min |
| QUAL-23 | Journalisation : pas de `LOGGING` propre au projet, identifiant de partie parfois faux dans le journal d'erreur (`session.py:457`), deux `except Exception: pass` muets (`agents/client.py:189, 200`), `logger` déclaré deux fois (`agents/provider.py:30, 33`), course minime sur les compteurs d'IA entre deux parties (`session.py:224`). | `ruff --select BLE`, `revue/stats_race.py` | 45 min |
| QUAL-24 | Documentation en retard : le README annonce 259 tests et omet les variables obligatoires des mentions légales et `MINIMUM_AGE`. | lecture | 25 min |
| QUAL-25 | Pages 400 et 403 (CSRF) de Django : leur style en ligne est bloqué par la CSP, et elles n'ont pas de favicon. Le bandeau IA de `/jouer/` est hors des zones repères (axe-core, « region »). | lecture, axe-core | 20 min |

### Constat écarté
- **« Les journaux INFO ne sortent jamais »** (relecture indépendante) : c'est vrai avec Django seul, faux en production. Daphne configure la journalisation au niveau INFO par défaut (`daphne/cli.py:234`, `--verbosity 1`). Seule l'absence de `LOGGING` propre au projet est retenue (QUAL-23).
- Le script d'origine `sec04_pseudos_reserves.py` affiche encore « FAILLE CONFIRMÉE » : c'est un faux positif. Son verdict ne regarde qu'un prompt construit à la main, et les 6 pseudos d'origine sont bien refusés par l'application.

---

## 6. Décisions et actions attendues du studio

1. **Tout de suite** : changer le mot de passe de l'admin de production (SEC-12).
2. **Avant le prochain déploiement** :
   - renseigner sur Render `PRIVACY_CONTACT_EMAIL`, `LEGAL_PUBLISHER_ADDRESS` et `LEGAL_PUBLICATION_DIRECTOR`, sinon le build échoue (RGPD-02) ;
   - vérifier l'état de la CI sur GitHub (QUAL-20).
3. **À confirmer** : les clauses contractuelles types avec OpenRouter, ou retirer la mention de la page pour ce fournisseur (RGPD-03).
4. **Décisions** : multi-parties (QUAL-02), licence (QUAL-16), budget quotidien global et son montant (COUT-06).

---

## 7. Plan de correction

### Lot A — avant mise en production (≈ 3 h 30)
| Ordre | ID | Action | Estimation |
|---|---|---|---|
| 1 | SEC-12 | Changer le mot de passe de l'admin de production, puis durcir `ensure_admin` | 20 min |
| 2 | QUAL-20 | Rendre la CI verte et déterministe | 30 min |
| 3 | SEC-10 | Vraie adresse du client derrière Render, purge des adresses expirées | 1 h |
| 4 | RGPD-06 | Journaux sans pseudo ni IP, page de confidentialité alignée, test | 1 h |
| 5 | FON-13 | Durée constante de la phase sorcière | 45 min |

### Lot B — ensuite (≈ 6 h)
COUT-06 (1 h), PERF-01 reste (échéance par tour et par requête, 1 h), FON-02 reste (ne plus envoyer « Tes alliés loups » le jour, ou filtrer la dénonciation de l'allié, 45 min), FON-14 (15 min), SEC-07 reste (normalisation, 30 min), SEC-04 reste (variantes de « Narrateur » et préfixe de l'auteur humain, 45 min), IA-03 (30 min), QUAL-21 (1 h), FON-11 (1 h). Les durées sont indicatives et le total arrondi.

### Lot C — pas urgent (≈ 5 h)
FON-15, FON-12, FON-16, COUT-07, SEC-11, SEC-13, SEC-14, QUAL-22, QUAL-23, QUAL-24, QUAL-25, le reste de FON-04 (borner le tour d'IA par le temps de débat restant) et de QUAL-13.

Les règles communes du premier plan s'appliquent : un commit `fix(<ID>)` par constat, avec son test et sa preuve rejouée.

---

## 8. Limites

- **Fournisseurs d'IA** : aucun appel réel. Les paramètres envoyés à OpenRouter (`reasoning.effort`, `data_collection`) et le comportement des modèles (paraphrases de FON-02, ventriloquie de QUAL-19) n'ont été testés qu'avec des faux clients.
- **GitHub** : les exécutions de la CI n'ont pas pu être consultées (accès non authentifié). L'échec est déduit d'une reproduction dans les mêmes conditions.
- **Render** : le comportement du proxy (en-têtes, adresse vue par Daphne) est déduit de la documentation et d'une simulation locale, pas observé en production.
- **Navigateurs** : parties jouées dans Chromium uniquement. La CSP `connect-src 'self'` avec `wss:` n'a pas été testée sous Safari.
- **Version** : ce rapport porte sur le commit `3178845`. Tout changement ultérieur doit être revérifié avec les scripts fournis.
