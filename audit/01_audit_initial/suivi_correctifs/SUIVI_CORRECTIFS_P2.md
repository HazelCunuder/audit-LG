# Suivi des correctifs — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](../RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](../REPARTITION_TACHES.md) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise, à traiter une fois les tâches prévues terminées ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

| ID | Bloc | Niveau proposé | Catégorie | Constat | Recommandation | Correctif déjà prévu | Estimation | Origine |
|---|---|---|---|---|---|---|---|---|
| COUT-06 | P2 | 🟣 Majeure | Coûts | Aucun budget global : le budget de jetons de COUT-01 est **par partie**. Il empêche une partie de déraper, mais pas un grand nombre de parties normales d'épuiser le quota quotidien partagé (≈ 1 000 requêtes par jour et par modèle Groq, 50 par jour pour le compte OpenRouter gratuit). La limitation par IP (SEC-02) et le coupe-circuit (COUT-04) réduisent ce risque sans fixer de plafond de dépense. | Budget quotidien global, calculé à partir des jetons déjà enregistrés en base par le suivi des coûts (`monitoring`, table `RoundCost`, parties du jour). Au-delà : plus de nouvelle partie avec de vraies IA, message clair sur la page d'accueil, avertissement dans les journaux. Réglable par une variable d'environnement, comme `AI_TOKEN_BUDGET`. | Aucun : SEC-02 et COUT-04 réduisent le risque sans le couvrir | 1 h | Revue de COUT-01 (9 déc. 2026) |
| FON-11 | P2 | 🔵 Mineure | Fonctionnel (prompts, cohérence du jeu) | Les IA savent qui est l'humain et le disent en jeu. Observé en réel le 9 déc. 2026 : « Camille, tu es le seul humain : as-tu une piste stratégique à partager ? ». Ce n'est pas une fuite (le joueur sait qu'il joue contre des IA), mais c'est incohérent : en jeu, tous les joueurs sont des villageois du même village, et l'humain se retrouve désigné et mis en avant. Deux causes : le prompt système annonce « un joueur humain et d'autres agents IA » (`agents/prompts.py`, `PROMPT_GENERAL_TEMPLATE`), et l'identifiant interne `human` apparaît dans chaque prompt (« Joueurs vivants : human (Camille), ia_1 (Ines)… »). | 1. Consigne : ne jamais parler de la nature des joueurs (humain ou IA) ni s'en servir comme argument ; tous les joueurs sont des villageois. La consigne AI Act (reconnaître être une IA si on le demande sincèrement) reste inchangée. 2. Ne plus montrer l'identifiant `human` aux IA : identifiants neutres et mélangés dans les prompts (par exemple `j1` à `j6`), traduits vers les vrais identifiants quand le moteur reçoit une cible. 3. Test qui vérifie qu'aucun prompt ne contient `human` ni « humain ». | Aucun. FON-09 (P2), QUAL-13 et QUAL-19 (P3) touchent les prompts sans couvrir ce point ; SEC-04 (P4) interdit seulement le **pseudo** `human`. | 1 h | Revue de PERF-01 (9 déc. 2026) |
| FON-12 | P2 | ⚪ Pas urgente | Fonctionnel (prompts) | Les fragments de personnalité sont rédigés au masculin (« charmant, chaleureux », « stratège froid », « très mauvais joueur et très mauvais perdant », « Anxieux ») et envoyés tels quels aux IA féminines (Ines, Sarah). La ligne de genre ajoutée par `assemble_system_prompt` (« accorde au féminin ce que tu dis de toi ») limite l'effet, mais le prompt se contredit lui-même. | Rédiger les fragments en épicène quand c'est possible (« tu as du charme », « tu analyses froidement »), sinon une variante féminine par fragment ; test qui assemble chaque prénom féminin et vérifie l'absence des adjectifs masculins listés. | Aucun : QUAL-15 (P3) ne traite que la liste des prénoms féminins. | 30 min | Revue de FON-09 (9 déc. 2026) |

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `resolve merge conflicts with dev`

**Objet.** Intégrer à la branche P2 les correctifs déjà fusionnés dans `dev` (blocs P1, P3 et P4 : SEC-01, SEC-02, SEC-08, FON-01, FON-04, QUAL-01, QUAL-18, RGPD-01, RGPD-02, RGPD-04…).

**Conflits résolus.**

| Fichier | P2 (cette branche) | `dev` | Résolution |
|---|---|---|---|
| `game/providers.py`, en-tête | `MAX_MESSAGE_LEN` importé de `engine/models.py` (COUT-02) | `MAX_MESSAGE_LEN = 500` local, `MIN_HUMAN_TURN_S` (FON-04) | Une seule définition, celle du moteur ; `MIN_HUMAN_TURN_S` conservé ; un seul `logger` (le `import logging` était dupliqué). |
| `RouterProvider.__init__` | paramètre `health` (COUT-01 : moment où le budget est épuisé) | paramètres `debate_time_left` (FON-04) et `on_turn` (QUAL-18) | Les trois paramètres. |
| `MonitoredClient.complete` | disjoncteur (PERF-01) et budget épuisé (COUT-01), journaux en avertissement | une seule erreur quand l'IA devient injoignable, sans contenu de prompt (QUAL-01) ; avertissement au retour | Disjoncteur conservé. Son ouverture est journalisée en **erreur** (alerte QUAL-01), l'appel d'essai échoué en avertissement, la fermeture en avertissement « IA de nouveau joignable ». Seul le type d'erreur est journalisé, jamais son texte ni le prompt. |
| `game/session.py` | `RouterProvider(..., health=...)` | `debate_time_left=..., on_turn=...` | Les trois arguments. |
| `game/tests/test_session.py` | ajout de `AIBudgetTests` (COUT-01) en fin de fichier | test des appels de nuit réécrit (FON-01) et nouvelles classes (SEC-02, RGPD-04, QUAL-01, FON-04, QUAL-18) | Version de `dev`, plus `AIBudgetTests` à la fin. |

**Tests adaptés, sans changer ce qu'ils vérifient.**
- `game/tests/test_providers.py`, test QUAL-01 de `dev` : avec le disjoncteur, une IA rétablie n'est rappelée qu'après le délai d'attente (30 s). Le test avance une horloge simulée avant l'appel de retour. Il vérifie toujours une seule erreur, l'avertissement de retour et l'absence de contenu de prompt.
- Test des transitions du disjoncteur (PERF-01) : niveaux mis à jour (ouverture en erreur, retour en avertissement).

**Vérifications.**
- 392 tests `pytest` et 163 tests Django, tous verts.
- `ruff --select F` : aucun nom non défini ni import en double dans le code de l'application.
- Preuves relancées après fusion :
  - `[non reproduit]` pour COUT-02, FON-02, FON-03, FON-05, FON-09, ainsi que FON-04 et QUAL-18 de `dev` ;
  - PERF-01 : 20 s par tour ;
  - COUT-05 : 0 requête sans clé.

---

### `fix(QUAL-14): remove unused cost report and document why messages stays`

**Problème.** L'audit relevait deux codes inutilisés : `RoundCostTracker.report()`, appelé seulement par ses tests, et `django.contrib.messages`, configuré mais jamais utilisé par le jeu.

**Vérification avant de supprimer.**
- `report()` : aucun appel hors de ses tests (recherche dans tout le dépôt, et dans la branche `dev` des autres blocs). Il ne sert pas non plus à l'export de QUAL-09 : il dépend d'une instance de suivi vivante, créée au lancement d'une partie, et ne peut pas exporter les parties passées depuis une commande. Un export lira directement les tables `Game` et `RoundCost`, ou passera par `manage.py dumpdata monitoring`.
- `django.contrib.messages` : **le constat de l'audit est faux sur ce point.** L'admin Django, qui sert à consulter les coûts, l'exige. Simulé avec des réglages sans `messages`, `manage.py check` échoue sur 3 erreurs (`admin.E404`, `admin.E406`, `admin.E409`), et le build Render échouerait aussi.
- Recherche plus large de code mort (`vulture` sur `agents`, `engine`, `game`, `monitoring` et `config`, et `ruff` pour les imports et variables inutilisés) : en dehors de `report()`, seulement des points d'entrée appelés par Django (contrôles système, méthodes de l'admin, consumer WebSocket, commande `ensure_admin`).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Code mort | `monitoring/cost.py` | `report()` et la constante `TOKEN_FIELDS`, qui ne servait qu'à elle, sont supprimées. Le docstring indique où consulter les chiffres : admin, ou tables `Game` et `RoundCost`. |
| Tests | `monitoring/tests/test_cost.py` | Les deux tests qui passaient par `report()` lisent maintenant la base. Ils vérifient la même chose, le cumul par manche, directement là où il est stocké. |
| Messages | `config/settings.py` | `django.contrib.messages` est conservé. Un commentaire explique qu'il est requis par l'admin, pour qu'il ne soit pas retiré à la prochaine relecture. |

**Tests.**
- 392 tests `pytest` et 114 tests Django, tous verts.
- `manage.py check` sans problème.
- Pas de test dédié au maintien de `messages` : `manage.py test` lance les contrôles système avant les tests. Vérifié : sans `messages`, il s'arrête sur `admin.E404`, `E406` et `E409` avant d'exécuter le moindre test.

**Alternative écartée.** Utiliser réellement `messages` pour les erreurs de la page d'accueil, au lieu des paramètres `?erreur=`. Ce serait une refonte de la vue de création de partie et de son gabarit (zone de SEC-04, bloc P4), sans gain fonctionnel : les codes `?erreur=` sont traduits en textes fixes, rien de ce que contient l'URL n'est affiché tel quel.

**À signaler au bloc P4.** L'audit proposait de réutiliser `report()` pour l'export de QUAL-09. Cet export devra lire les tables `Game` et `RoundCost`.

**Limites connues.** Le rapport d'audit (`RAPPORT_AUDIT.md`, QUAL-14) n'est pas modifié : il reste le livrable du jour 1. La correction du constat est consignée ici.

---

### `fix(COUT-05): never call an AI provider without an API key`

**Problème.** `build_ai_provider` construisait toujours le client OpenRouter. Sans `OPENROUTER_API_KEY`, cas courant en local où seule la clé Groq est renseignée, chaque tour où Groq échouait envoyait une requête par modèle OpenRouter avec l'en-tête `Bearer None`. Ces requêtes étaient forcément refusées, et elles coûtaient du temps sur l'échéance du tour. Sans aucune clé, rien ne prévenait avant la partie.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Client | `agents/client.py` | Propriété `configured` : une clé et au moins un modèle. Une clé vide ou faite d'espaces (`OPENROUTER_API_KEY=`, comme dans `.env.example`) compte comme absente. Un client non configuré échoue aussitôt, sans requête : protection valable aussi pour les scripts et les futurs usages. |
| Assemblage | `game/providers.py` | Seuls les fournisseurs configurés sont mis dans la chaîne : Groq puis OpenRouter, l'un des deux, ou les deux en secours l'un de l'autre. Sans aucune clé : erreur journalisée à chaque partie lancée. Chaque tour échoue alors sans requête et le bandeau « IA injoignables » s'affiche (PERF-01). |
| Contrôles système | `game/checks.py`, `render.yaml` | Aucune clé et `FAKE_AI` désactivé :<br>- **en développement** (`DEBUG`) : avertissement `game.W001` au lancement du serveur. Ce n'est pas une erreur, car elle bloquerait aussi `manage.py test` sur une machine sans clé ;<br>- **au déploiement** : erreur `game.E002` dans `check --deploy`, comme `game.E001` pour les mentions légales. Le build Render (`--fail-level ERROR`) échoue au lieu de mettre en ligne un jeu où aucune IA ne joue. `FAKE_AI=1` reste possible pour une démonstration. |
| Documentation | `README.md`, `config/settings.py` | Comportement sans clé précisé dans le tableau des variables et dans le commentaire de `FAKE_AI`. |
| Preuve | `audit/preuves/scripts/verifications_complementaires.py` | Le contrôle COUT-05 passe par la vraie chaîne (`build_ai_provider`) et compte les requêtes envoyées avec `Bearer None`, au lieu d'afficher seulement `api_key=None`. |

**Tests.**
- 392 tests `pytest` et 114 tests Django, tous verts.
- Nouveaux tests :
  - client sans clé (absente, vide, espaces) : échec immédiat, aucune requête ;
  - client sans modèle non configuré ;
  - les quatre cas d'assemblage : les deux clés, Groq seul, OpenRouter seul, clé vide ;
  - aucune clé : erreur journalisée et aucune requête ;
  - `game.W001` en développement seulement, `game.E002` au déploiement, aucun des deux avec une clé ou `FAKE_AI` ;
  - vérifié aussi en réel : `check --deploy --fail-level ERROR` sans clé signale `game.E002` et échoue ; avec le `.env`, aucun contrôle ne signale rien.
- Preuve : 2 requêtes `Bearer None` sur 5 à chaque tour où Groq échoue avant, 0 sur 3 après.
- `perf01_latence_pire_cas.py` inchangé : 20 s par tour en panne totale.

**Relecture.** La première version ne levait qu'un avertissement. Le build Render (`check --deploy --fail-level ERROR`) aurait donc mis en ligne un site sans clé. D'où l'erreur `game.E002` au déploiement.

**Limites connues.**
- Une clé présente mais invalide (révoquée, mal copiée) n'est détectée qu'au premier appel, par un refus 401. La vérifier au démarrage demanderait un appel réseau à chaque lancement.
- Pendant la reprise, la mesure PERF-01 de `verifications_complementaires.py` est tombée à 0 s : la section utilisait un import supprimé avec l'ancien contrôle COUT-05, et l'erreur était avalée par un `except Exception`. Corrigé, la mesure est revenue à 20 s.

---

### `fix(FON-09): one rule for role claims, confession forbidden and bluff allowed`

**Problème.** Rôle et personnalité sont tirés indépendamment, et leurs consignes sur la révélation du rôle se contredisaient, sans règle pour les départager :
- un loup stratège ou manipulateur lisait « ne révèle jamais que tu es loup » (rôle) et « tu peux révéler ton rôle réel » (personnalité) ;
- une sorcière impulsive (mauvais joueur, impatiente, paranoïaque) lisait « sans révéler ton rôle sauf si c'est stratégique » (rôle) et « tu ne révèles jamais ton rôle réel » (personnalité).

La nouvelle preuve trouve 5 combinaisons contradictoires sur 15. Le modèle tranche alors au hasard.

**Règle retenue.** Annoncer un rôle n'est jamais une preuve : les autres ne peuvent pas le vérifier. La règle porte donc sur la façon de le dire, pas sur le rôle :
- **l'aveu est interdit à tous** : révéler son rôle par maladresse, sous la pression ou sous le coup de la colère ;
- **le bluff est permis à tous**, loup compris : annoncer un rôle, le sien ou un autre, même en disant la vérité (« Oui, c'est moi le loup, votez donc pour moi ! »), si c'est un coup calculé pour son camp.

La règle est écrite une seule fois, dans le bloc général. Les rôles n'en ont plus de propre. Les personnalités ne font que colorer son usage.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Règle unique | `agents/prompts.py` | Bloc général : « Ne révèle jamais ton rôle réel par aveu, maladresse ou pression. Annoncer un rôle, le tien ou un autre, est un bluff invérifiable : permis, même vrai, si c'est un coup calculé pour ton camp. » |
| Loup | `agents/prompts.py` | « ne révèle jamais que tu es loup » est retiré du rôle : la règle générale s'applique. « Fais-toi passer pour un simple villageois, mens si nécessaire » reste. |
| Sorcière | `agents/prompts.py` | La permission propre au rôle (« sauf si c'est stratégique ») est remplacée par la conséquence en jeu : « Annoncer ton rôle peut t'éviter un vote, mais si on te croit, les loups sauront qui viser. » |
| Stratège, manipulateur | `agents/prompts.py` | « tu peux révéler ton rôle réel » devient un bluff : « Le bluff sur ton rôle, vrai ou faux, fait partie de tes coups calculés » ; « Annoncer un rôle, vrai ou faux, est l'un de tes outils de manipulation ». |
| Personnalités impulsives | — | « Même en colère, tu ne révèles jamais ton rôle réel » est conservé : c'est l'interdiction de l'aveu, cohérente avec la règle générale. |
| Filtre côté serveur | `agents/provider.py` | Inchangé sur le fond : un loup qui annonce son propre rôle n'est pas filtré, puisque c'est un bluff permis. Dénoncer son allié reste filtré (FON-02) : ce n'est pas un bluff sur soi, c'est livrer un autre joueur. Le commentaire est mis à jour. |
| Preuve | `audit/preuves/scripts/fon09_regles_revelation.py`, `run_all.sh`, `README.md` | Nouveau script : assemble le prompt réel des 15 combinaisons et cherche une permission et une interdiction qui s'appliquent au même joueur. `cout03_taille_prompt.py`, qui manquait, est aussi ajouté à `run_all.sh`. |

**Tests.**
- 385 tests `pytest` et 108 tests Django, tous verts.
- Nouveaux tests ou tests adaptés :
  - règle unique présente une fois dans chacune des 15 combinaisons ;
  - aucun rôle ne porte de règle de révélation propre ;
  - plus aucune permission de « révéler » ;
  - le stratège et le manipulateur bluffent ;
  - les personnalités impulsives gardent l'interdiction de l'aveu ;
  - le filtre laisse passer « Je suis loup. » et « Oui, c'est moi le loup-garou, votez donc pour moi ! ».
- Preuve `fon09_regles_revelation.py` : 5 combinaisons contradictoires sur 15 avant (vérifié sur le prompt du commit précédent), 0 après.
- Aucun appel LLM réel : la cohérence du texte se vérifie sans réseau. Mesurer l'effet sur le comportement demanderait de nombreux appels par combinaison.

**Mesures.** Le prompt système passe de 860 à 894 jetons en moyenne (+4 %).

**Limites connues.** La frontière entre aveu et bluff est laissée au jugement du modèle : aucun filtre ne peut distinguer un « je suis loup » calculé d'un aveu maladroit. C'est le choix assumé : un vrai joueur peut faire les deux.

---

### `fix(FON-03): retry invalid votes with the reason and map pseudos to player ids`

**Problème.** Le vote n'était relancé que si la réponse était absente. Une IA qui votait « Sarah » au lieu de « ia_2 » (erreur déjà observée en jeu, d'où la consigne insistante du prompt) voyait son vote remplacé par un tirage au sort, sans seconde chance. La preuve montrait 6 votes sur 6 tirés au sort. Un vote au hasard fausse la partie : il peut éliminer un innocent que personne n'accusait.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Cible ramenée à l'identifiant | `agents/provider.py` | Seules quelques écritures sont reconnues : la cible entière, ponctuation, casse et accents mis à part, doit être l'identifiant d'un joueur vivant, son pseudo, ou les deux pour le même joueur (« Sarah », « sarah », « Helene », « « Sarah » », « ia_2 (Sarah) », « ia_2. »). Elle est alors remplacée par l'identifiant, sans appel en plus. Tout le reste (« pas Sarah », « Je vote Sarah », « ia_2 (Paul) », « Sarah ou Hélène ») est laissé au moteur, qui refuse et relance : deviner risquerait de compter un vote contre la mauvaise personne. S'applique à toutes les actions des IA (vote, victime des loups, potions). Chaque correction est journalisée en avertissement. |
| Relance du vote invalide | `engine/provider.py`, `engine/day.py` | `request_with_retry` accepte une fonction `error_for` : une réponse présente mais inutilisable est redemandée une fois, avec la raison du refus dans le contexte (`previous_error`). Pour le vote, `vote_error` explique le refus en français : personne désigné, vote contre soi-même, identifiant inconnu ou joueur mort. La règle reste celle de `validated_target`. La cible écrite par le modèle n'est recopiée dans la raison que si c'est un nom court (30 caractères au plus, sans ponctuation). Un texte libre n'est jamais renvoyé à l'IA hors des balises `<message>`, où il ressemblerait à une consigne. |
| Prompt de relance | `agents/provider.py` | À la relance, l'IA lit « Ta réponse précédente n'a pas été retenue : … Réponds de nouveau. », avant la consigne habituelle sur les identifiants. |
| Preuve | `audit/preuves/scripts/verifications_complementaires.py` | Le contrôle FON-03 passe par `collect_votes`, le vrai chemin du vote, et mesure le nombre d'appels au lieu d'afficher un texte fixe. |

**Relecture.** La première version reconnaissait un pseudo n'importe où dans la cible : « pas Sarah » serait devenu un vote contre Sarah, et « ia_2 (Paul) » aurait été accepté comme ia_2. Elle recopiait aussi jusqu'à 40 caractères de texte libre du modèle dans le prompt de relance. Les deux points sont corrigés.

**Pourquoi le moteur reste strict.** La conversion pseudo → identifiant est faite dans l'adaptateur IA, qui traduit déjà la sortie du modèle (identifiants remplacés par les pseudos dans les messages, filtre anti-fuite). Le moteur continue de n'accepter que des identifiants valides : « l'IA propose, le moteur valide ».

**Cohérence avec le jeu.**
- Les pseudos sont uniques : l'humain ne peut pas prendre un prénom d'IA (`RESERVED_PSEUDOS`).
- Le nombre de tentatives ne change pas : 2 par votant. Un appel de plus n'a lieu que si le premier vote est invalide, là où l'ancien code tirait le vote au sort.
- Un humain ne peut envoyer une cible invalide qu'en forgeant une trame : sa relance, sur la même clé, est sautée comme avant, sans seconde attente.
- La nuit, il n'y a pas de relance supplémentaire. Les loups ont déjà 3 tours de concertation, et la sorcière garde un seul appel par potion. Elles profitent quand même de la conversion pseudo → identifiant.

**Tests.**
- 363 tests `pytest` et 108 tests Django, tous verts.
- Nouveaux tests :
  - relance avec la raison du refus, contexte d'origine non modifié ;
  - réponse absente relancée sans raison ;
  - vote corrigé à la relance compté normalement ;
  - deux votes invalides, puis tirage au sort comme avant ;
  - raison du refus pour chaque cas (soi-même, inconnu, mort, abstention, mauvais type d'action) ;
  - conversion des cibles (pseudo, casse, accents, guillemets, identifiant décoré, `ia_1` non reconnu dans `ia_10`) ;
  - cibles laissées au moteur : négation, phrase, identifiant et pseudo incohérents, cible ambiguë ou inconnue ;
  - texte libre du modèle jamais recopié dans la raison du refus ;
  - ligne de relance affichée seulement à la relance.
- Preuves :
  - `agents_sorties_non_controlees.py` : `[FAILLE CONFIRMÉE]` devient `[non reproduit]` ;
  - `verifications_complementaires.py` : « 1 appel, pas de relance » devient « 2 appels par votant, relance avec la raison du refus ».
- Aucun appel LLM réel : la conversion et la relance se testent sans réseau.

**Limites connues.**
- La ligne IA-01 de `agents_sorties_non_controlees.py` montre encore 6 votes sur 6 tirés au sort : son fournisseur scripté renvoie « Sarah » à chaque appel et ne passe pas par l'adaptateur IA. C'est voulu : il vérifie l'annonce des votes par défaut (IA-01), pas la conversion.
- Une IA qui se trompe deux fois de suite voit son vote tiré au sort, comme avant.
- Au pire, un vote d'IA coûte 4 appels : 2 tentatives, chacune avec la relance anti-fuite des loups (FON-02). C'était déjà le maximum avant ce correctif.

### `fix(FON-05): ask providers for JSON mode and extract the answer from surrounding text`

**Problème.** L'analyse des réponses exigeait du JSON pur. Une réponse valide entourée d'un bloc ```` ```json ````, précédée d'un raisonnement `<think>…</think>` ou d'une phrase (« Voici ma réponse : ») était rejetée en bloc. L'appel était payé et le tour perdu ; pour un vote, l'appel était relancé, donc payé deux fois.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Mode JSON | `agents/client.py` | Chaque requête demande `response_format: {"type": "json_object"}`, à Groq comme à OpenRouter : le fournisseur contraint la génération à un objet JSON valide. OpenRouter ignore ce champ pour les modèles qui ne le gèrent pas. |
| Refus du fournisseur | `agents/client.py` | Si un modèle produit malgré tout autre chose que du JSON, Groq refuse la réponse (`json_validate_failed`). Le modèle suivant répond dans le même tour, au lieu d'un tour perdu, et un avertissement est journalisé. |
| Prompt | `agents/prompts.py` | La ligne de format dit « un seul objet JSON » : le mode JSON exige que le mot JSON figure dans les messages. |
| Analyse tolérante | `agents/schema.py` | Si le texte n'est pas du JSON pur, on retire le raisonnement `<think>…</think>` (il peut contenir un brouillon), puis on cherche les objets JSON complets ayant exactement les clés du contrat. Une seule réponse possible : elle passe la validation stricte habituelle. Aucune, ou plusieurs réponses différentes : rejet, sans deviner. Chaque extraction est journalisée en avertissement : le projet n'a pas de configuration `LOGGING`, seuls les avertissements apparaissent dans les journaux. On peut ainsi mesurer la fréquence du cas en production. |

**Alternatives écartées.**
- Sorties structurées (`response_format: json_schema`, strictes) : elles garantiraient aussi les clés et les types d'action, mais leur prise en charge varie selon le modèle. Un modèle qui ne les gère pas échouerait à chaque appel. Le contrat est déjà validé strictement côté serveur, pour un gain faible sur un constat mineur.
- Récupérer la génération refusée par Groq (`failed_generation`) au lieu d'appeler le modèle suivant : un appel de moins dans un cas rare, mais le client dépendrait alors du contrat de réponse, et une génération inexploitable ferait perdre le tour.

**Pourquoi les deux.** Le mode JSON évite le problème à la source sur les modèles qui le gèrent. L'analyse tolérante couvre les modèles de secours OpenRouter, pour lesquels le champ peut être ignoré. La validation stricte des clés, des types et des actions n'est pas assouplie.

**Tests.**
- 326 tests `pytest` et 108 tests Django, tous verts.
- Le test `test_parse_response_rejects_surrounding_prose` est remplacé, comme le recommandait l'audit.
- Nouveaux tests :
  - extraction depuis une phrase, un bloc ```` ```json ````, un `<think>`, un texte après la réponse, des accolades sans JSON ;
  - brouillon dans le raisonnement ignoré ;
  - même réponse répétée acceptée ;
  - deux réponses différentes rejetées ;
  - JSON tronqué, clés en trop, action inconnue et sous-objet seul toujours rejetés ;
  - `response_format` envoyé aux deux fournisseurs ;
  - refus `json_validate_failed` journalisé, puis réponse du modèle suivant ;
  - extraction journalisée en avertissement.
- Preuve `agents_sorties_non_controlees.py` : les 3 cas FON-05 passent de `[FAILLE CONFIRMÉE]` à `[non reproduit]`.
- Vérification réelle avec 3 appels (`cout02_sortie_reelle.py`, un par modèle Groq, avec la requête de production) : `qwen/qwen3.8-27b`, `openai/gpt-oss-120b` et `openai/gpt-oss-20b` acceptent le mode JSON et renvoient un JSON valide. Le second passage, avec `--openrouter`, a refait ces 3 appels Groq : 8 appels réels au total pour ce correctif.

**Limites connues.**
- Modèles OpenRouter non vérifiés en réel : les 2 appels de `cout02_sortie_reelle.py --openrouter` ont reçu un refus 429 de l'hébergeur gratuit, sans rapport avec le mode JSON. OpenRouter ignore les paramètres qu'un hébergeur ne gère pas (sauf `require_parameters`, non utilisé) : s'ils ignorent le mode JSON, l'analyse tolérante prend le relais ; s'ils le refusaient par une erreur, le client passerait au modèle suivant. À vérifier avec `cout02_sortie_reelle.py --openrouter` (2 appels).
- Quand Groq refuse une génération (`json_validate_failed`), la réponse 400 ne transmet pas d'usage : ces jetons ne sont pas comptés dans le budget de la partie. Le cas est rare, puisque le mode JSON contraint la génération.
- Un `<think>` non fermé n'est pas retiré. Ce cas correspond à une réponse coupée, déjà écartée par la vérification `finish_reason: length` (COUT-02).
- Une réponse vraiment invalide (cible inconnue, pseudo au lieu de l'identifiant) reste refusée : c'est l'objet de FON-03.

### `fix(COUT-03): window for AI history and reduce  system prompt`

**Problème.** Chaque appel à une IA renvoyait toute la partie depuis le début, plus un prompt système d'environ 1 100 jetons. Sur une partie longue, l'historique grossissait d'environ 530 jetons par jour de débat. Depuis COUT-01, les parties durent 2 à 3 manches : le prompt système, renvoyé à l'identique à chaque appel, représentait 75 % des jetons envoyés.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Fenêtre d'historique | `engine/context.py`, `engine/models.py`, `engine/engine.py` | Les annonces du moteur (morts, rôles révélés, votes nominatifs, éliminations) sont toujours transmises : elles forment le résumé des jours passés, calculé sans appel au LLM. Les messages des joueurs ne le sont que pour le jour en cours et la veille (`HISTORY_DAYS = 2`). Quand des discussions anciennes sont retirées, une ligne du narrateur le signale à l'IA, pour qu'elle n'invente pas ce qu'elle ne voit plus. Le moteur note la position de chaque lever du jour (`day_log_starts`) : aucune reconnaissance de texte. |
| Salon des loups | `engine/context.py`, `engine/night.py` | La nuit, un loup ne reçoit que la concertation de la nuit en cours (`wolf_night_log_start`). Les nuits passées sont déjà résumées par `my_night_actions` (FON-02). |
| Journal réel | — | Le journal complet n'est jamais modifié : seul le contexte envoyé aux IA est réduit. L'interface et le moteur gardent tout. |
| Prompt système | `agents/prompts.py` | Texte condensé sans retirer de règle : les phrases vérifiées par les tests, qui corrigent chacune un défaut observé en jeu, sont conservées mot pour mot. Les explications redondantes sont supprimées. L'écart au texte approuvé est documenté en tête du module, comme les précédents. |
| Preuve | `audit/preuves/scripts/cout03_taille_prompt.py`, `audit/preuves/README.md` | Nouveau script : taille du prompt système par rôle et personnalité, et taille de l'historique envoyé jour après jour sur une partie longue de 8 jours. Les parties réelles étant désormais courtes, `cout_mesure_partie.py` ne montrait plus la croissance de l'historique. |

**Relecture du prompt condensé.** Une comparaison ligne à ligne avec l'ancien texte a trouvé des consignes perdues pendant la condensation. Elles sont rétablies :
- « Joue pour ton camp » chez les personnalités impatiente, paranoïaque, manipulatrice et stratège ;
- la sorcière peut utiliser une potion, les deux la même nuit, ou aucune ;
- « tu te contredis **parfois** » chez le mauvais joueur ;
- « on apprend seulement au matin qui est mort » ;
- entre loups, « tous les autres sont du village ».

La formulation « tu décides seule » de la sorcière est remplacée par une tournure neutre : une IA sorcière peut être un personnage masculin.

**Pourquoi garder les faits plutôt qu'un résumé rédigé.** Les annonces du moteur sont exactes et déjà rédigées. Les votes nominatifs suffisent à raisonner (« qui a voté pour qui »). Un résumé des discussions supposerait un appel au LLM, donc un coût et un risque d'invention.

**Prompt caching.** Groq met en cache un préfixe identique pour certains modèles (`gpt-oss`), avec une remise de 50 % sur les jetons en cache. Le prompt système, placé en premier et identique d'un appel à l'autre, en profite déjà quand c'est possible. Rien n'indique que la mise en cache allège les quotas du palier gratuit : raccourcir le prompt reste donc utile.

**Tests.**
- 311 tests `pytest` et 108 tests Django, tous verts.
- Nouveaux tests :
  - partie courte transmise en entier ;
  - jours anciens réduits aux faits, avec une seule ligne d'avertissement ;
  - journal réel jamais modifié ;
  - taille du contexte bornée sur une partie longue ;
  - salon des loups limité à la nuit en cours ;
  - repères posés par le moteur.
- Toutes les phrases verrouillées du prompt passent les tests existants.
- Les nouveaux tests échouent sur le code précédent.
- Vérification réelle avec 4 appels (débat d'un villageois, débat d'un loup accusé, concertation des loups, soin de la sorcière) : JSON valide, en français, dans le personnage, actions valides, aucune fuite.

**Mesures.**

| Indicateur | Avant | Après | Outil |
|---|---|---|---|
| Prompt système, moyenne sur les 15 combinaisons rôle × personnalité | 1 105 jetons (955 à 1 225) | 860 jetons (746 à 967) | `cout03_taille_prompt.py` |
| Bloc général du prompt système | 690 jetons | 528 jetons | `cout03_taille_prompt.py` |
| Historique envoyé le jour 8 d'une partie longue | 3 980 jetons | 1 498 jetons | `cout03_taille_prompt.py` |
| Croissance de l'historique par jour | ≈ 530 jetons | ≈ 110 jetons (les faits seulement) | `cout03_taille_prompt.py` |
| Jetons d'entrée par partie (40 parties) | 37 812 | 31 168 (−18 %) | `cout_mesure_partie.py 40 3` |
| Jetons par appel, médiane / maximum | 1 545 / 2 103 | 1 284 / 1 585 | `cout_mesure_partie.py 40 3` |

**Limites connues.**
- Les faits des jours anciens restent tous transmis : l'historique croît encore d'environ 110 jetons par jour. Sur 10 cycles au plus, cela reste faible, et ces faits servent à raisonner.
- Les 4 appels réels montrent des réponses cohérentes, mais quelques inventions subsistent (« il mouline depuis le petit matin »), comme avec l'ancien prompt. Un échantillon de 4 appels ne permet pas de prouver l'absence de régression : une comparaison plus large, avant et après, demanderait des dizaines d'appels.

---

### `fix(FON-02): keep wolves den out of AI prompt and filter wolf leaks`

**Problème.** Le jour, un loup IA recevait tout le salon des loups dans son contexte, y compris pendant le débat public et le vote. Seule une phrase de consigne lui demandait de ne pas en parler, et son message était publié tel quel. Le cas s'était déjà produit (commit `4fafff0`, qui a ajouté ce rappel) : un message comme « Cette nuit dans l'antre, Benji et moi avons choisi notre victime » démasquait les loups et ruinait la partie.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Contexte | `engine/context.py` | Le salon des loups n'est transmis à un loup que pendant la nuit des loups, où il sert à se concerter. Le jour et pendant la phase de la sorcière, il ne l'est plus. |
| Résumé des nuits | `engine/engine.py`, `agents/provider.py` | Chaque nuit, la cible désignée est enregistrée pour chaque loup vivant, au même format que les potions de la sorcière (`my_night_actions`, FON-08 : `{cycle, type, target}`). Le jour, le prompt du loup affiche « nuit 1 : les loups ont désigné Sarah comme victime (mort) », sous l'intitulé « seuls les loups les connaissent ». Le loup garde ainsi les faits utiles à sa stratégie, sans le texte brut de la concertation. |
| Filtre de sortie | `agents/provider.py` | Le jour, le message public d'un loup IA est vérifié : vocabulaire de l'antre ou du salon, « notre victime », « mon allié », « on a dévoré », verbes comme « choisi » et « désigné » associés à « cette nuit » dans la même phrase, et révélation du binôme (« Benji et moi sommes loups », « nous sommes les loups », « il est loup comme moi »). Comparaison sans accents ni majuscules. En cas de fuite, l'IA est relancée **une fois** avec une consigne de reformulation ; si la fuite persiste, le message n'est pas publié, mais l'action (le vote) reste valable. Chaque refus est journalisé avec le nom de l'IA, sans le contenu du message. L'humain n'est pas filtré : se dévoiler est son choix de jeu. |

**Faux positifs évités.** Les phrases ordinaires du débat ne sont pas filtrées : « Hier, on a éliminé Sarah au vote », « On a choisi de voter contre Benji », « Benji et moi avons choisi de voter contre Ines », « La victime de cette nuit est Ines », « Nos cibles pour le vote », « Nous sommes tous du même village », « On est loin d'avoir trouvé les loups », « contre les loups comme moi je le pense ». Les verbes ambigus ne comptent que s'ils sont associés à la nuit. Se dévoiler seul (« Je suis loup ») et accuser son allié restent possibles : ce sont des choix de jeu, pas des fuites.

**Tests.**
- 305 tests `pytest` et 108 tests Django, tous verts.
- Nouveaux tests :
  - salon des loups présent seulement pendant la nuit des loups ;
  - cible de la nuit enregistrée pour chaque loup vivant, et pour personne d'autre ;
  - résumé présent et salon absent dans le prompt de jour ;
  - fuites détectées et faux positifs évités ;
  - nouvel essai unique avec la consigne de reformulation ;
  - message retiré et vote conservé après deux fuites ;
  - pas de filtre la nuit dans l'antre, ni pour un villageois.
- Les nouveaux tests échouent sur le code précédent.
- Vérification réelle avec un appel : de jour, un loup IA joue normalement avec le seul résumé, sans fuite.

**Mesures** (`agents_sorties_non_controlees.py`) :

| Constat de l'audit | Avant | Après |
|---|---|---|
| Le contexte d'un loup IA contient le salon des loups pendant le débat public | `[FAILLE CONFIRMÉE]` | `[non reproduit]` |
| Un message qui trahit l'antre est publié tel quel dans le salon public | `[FAILLE CONFIRMÉE]` | `[non reproduit]` |

**Limites connues.**
- Le filtre repose sur une liste de tournures : une fuite formulée autrement (« Benji partage mon secret ») passerait. Le retrait du salon des loups du contexte de jour reste la protection principale, puisque l'IA n'a plus le texte de la concertation sous les yeux.
- Un loup IA peut toujours accuser son allié ou se dévoiler lui-même : ce sont des choix de jeu, pas des fuites (règles de révélation : FON-09).
- La relance après une fuite est un nouvel appel, avec sa propre échéance de 20 s (PERF-01) : un tour concerné peut donc durer jusqu'à 40 s. Le cas est rare, et le coût reste borné par le budget de la partie (COUT-01).

---

### `fix(PERF-01): limit duration of IA turns`

**Problème.** Rien ne bornait la durée d'un tour d'IA. Le client essayait chaque modèle avec 15 s de délai réseau, pouvait attendre jusqu'à 60 s sur un quota par minute, refaisait un passage complet, puis recommençait chez le fournisseur de secours. En cas de panne, un tour durait jusqu'à 210 s, et une phase de vote (5 IA × 2 tentatives) jusqu'à 35 minutes, avec pour seul retour « X réfléchit… ». L'humain, lui, était limité à 75 s.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Échéance du tour | `agents/client.py`, `game/providers.py` | `TurnDeadlineClient` donne à chaque tour d'IA une échéance unique de 20 s (`TURN_DEADLINE_S`), transmise à toute la chaîne : modèles, attente sur quota et fournisseur de secours. Au-delà, l'IA passe son tour et le moteur applique son repli. |
| Délai réseau | `agents/client.py` | Chaque requête HTTP est limitée à 8 s (`HTTP_TIMEOUT_S`, contre 15 s), et jamais au-delà du temps restant du tour. Aucune requête n'est lancée s'il reste moins d'1 s. |
| Attente sur quota | `agents/client.py` | L'attente sur un quota par minute (429) n'est conservée que si elle tient dans le temps restant du tour : quelques secondes de quota ne font pas passer le joueur (intention d'origine du commit `40c5260`), mais une attente de 60 s n'est plus possible en partie. Sinon, le fournisseur suivant prend le relais tout de suite. Sans échéance (hors partie), le comportement est inchangé. |
| Fournisseur de secours | `agents/client.py` | `FallbackClient` ne démarre plus un fournisseur une fois l'échéance du tour atteinte. |
| Disjoncteur | `game/providers.py` | Après 2 échecs consécutifs (le seuil existant du bandeau « IA injoignables »), `MonitoredClient` fait échouer les appels immédiatement pendant 30 s (`AIHealth.COOLDOWN_S`) au lieu d'attendre 20 s chacun. Un appel d'essai est ensuite retenté : un succès referme le disjoncteur, un échec le réarme. L'épuisement du budget de jetons (COUT-01) ne le déclenche pas. Sans disjoncteur, un vote avec 5 IA en panne aurait encore duré 5 × 2 × 20 s = 200 s. |
| Journaux | `game/providers.py` | Ouverture du disjoncteur et appel d'essai échoué journalisés en avertissement, fermeture en information, avec le nombre d'échecs et la cause, sans contenu de message. Un échec isolé et les échecs immédiats pendant le délai ne produisent pas de journal. |
| Testabilité | `agents/client.py`, `game/providers.py` | Horloge injectable (`clock`) dans les clients et le disjoncteur, pour simuler les pannes sans attendre. |
| Preuves | `audit/preuves/scripts/perf01_latence_pire_cas.py`, `verifications_complementaires.py`, `audit/preuves/README.md` | La preuve reproduit la chaîne de production (disjoncteur, échéance, Groq puis OpenRouter) et simule une vraie phase de vote, au lieu de calculer le vote par une formule. |

**Tests.**
- 274 tests `pytest` et 108 tests Django, tous verts.
- Nouveaux tests (horloge simulée) :
  - une panne totale ne dépasse pas l'échéance ;
  - délais de chaque requête (8 s, 8 s, puis le temps restant) ;
  - attente sur quota ignorée si elle ne tient pas, gardée si elle tient ;
  - fournisseur de secours non démarré après l'échéance ;
  - disjoncteur (échec immédiat pendant le délai, appel d'essai, réarmement, budget épuisé sans effet) ;
  - journaux du disjoncteur (ouverture, essai échoué, fermeture, une fois chacun ; rien pour un échec isolé) ;
  - échéance présente dans la chaîne de production.
- Tests adaptés : délai HTTP de 8 s au lieu de 15 s ; nouvel essai après le délai du disjoncteur ; chaîne de clients avec un maillon de plus.
- Vérification réelle avec un seul appel à travers toute la chaîne de production : réponse en 0,8 s, délai HTTP envoyé de 8 s.

**Mesures** (`perf01_latence_pire_cas.py`, horloge simulée) :

| Indicateur | Avant | Après | Objectif du rapport |
|---|---|---|---|
| Pire durée d'un tour d'IA | 210 s | 20 s | ≤ 20 s |
| Pire durée d'une phase de vote (5 IA en panne, 2 tentatives chacune) | 2 100 s (35 min) | 40 s | ≤ 120 s |

**Limites connues.**
- Un tour d'IA commencé juste avant la fin du débat peut encore le prolonger de 20 s au plus : l'échéance du tour ne tient pas compte du temps de débat restant.
- Le délai de `requests` s'applique à la connexion et à chaque lecture, pas au total d'une requête. C'est sans effet ici (la réponse arrive en un seul bloc), mais une réponse envoyée très lentement par morceaux pourrait dépasser 8 s.

---

### `fix(COUT-02): limit size of IA answers`

**Problème.** Les réponses des IA n'avaient aucune limite :
- **Taille des messages** : un message d'IA de n'importe quelle longueur était accepté (10 000 caractères dans la preuve de l'audit), affiché tel quel, puis renvoyé dans le prompt de toutes les IA pendant le reste de la partie. Le message de l'humain, lui, était déjà limité à 500 caractères.
- **Paramètres des requêtes** : elles ne fixaient ni plafond de jetons produits, ni effort de raisonnement. Mesuré en réel, `gpt-oss` produisait ≈ 270 jetons par tour, dont ≈ 240 de raisonnement, pour un message de 40 à 60 caractères.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Limite commune | `engine/models.py`, `game/providers.py` | `MAX_MESSAGE_LEN = 500` défini une seule fois dans le moteur. La même fonction de coupe s'applique à l'humain et aux IA (pour l'humain, la zone de saisie limite déjà à 500 : c'est un filet de sécurité). |
| Messages trop longs | `agents/schema.py` | `truncate_message` garde les phrases complètes qui tiennent dans les 500 caractères, sans « … » ; la typographie française est prise en compte (« Tu mens ! »), et « 3.14 » ne compte pas comme une fin de phrase. Sans fin de phrase assez loin (au moins la moitié de la limite), coupe sur une fin de mot terminée par « … ». L'action éventuelle est conservée. |
| Consigne | `agents/prompts.py` | Le format de réponse indique « 500 caractères au plus », pour que la coupe reste exceptionnelle. |
| Requêtes Groq | `agents/client.py` | `max_completion_tokens: 400` (`max_tokens` est déprécié chez Groq). Effort de raisonnement minimal selon la famille du modèle : `low` pour `gpt-oss` (qui ne peut pas le désactiver), `none` pour `qwen3`, rien pour les modèles qui ne raisonnent pas (le paramètre y serait refusé). |
| Requêtes OpenRouter | `agents/client.py` | `max_tokens: 400` et `reasoning: {effort: none}` ; la préférence `data_collection: deny` (RGPD-03) est conservée. |
| Réponse coupée | `agents/client.py`, `game/session.py`, `monitoring/cost.py` | Une réponse arrêtée par le plafond (`finish_reason = length`) contient un JSON tronqué : elle est traitée comme un échec du modèle, et le suivant répond. Ses jetons sont comptés partout où ils sont facturés : suivi des coûts, budget de la partie (COUT-01) et badge de jetons affiché au joueur. Un avertissement est journalisé (modèle, jetons produits, sans contenu) pour vérifier en production que le plafond n'est pas trop bas. |
| Preuve | `audit/preuves/scripts/cout02_sortie_reelle.py`, `audit/preuves/README.md` | Nouveau script de mesure réelle : jetons produits par chaque modèle configuré pour un même tour de débat, raisonnement compris, avec une requête par modèle au plus. |

**Pourquoi 400 jetons et pas 300.** Une réponse complète (message de 500 caractères et action) tient en moins de 200 jetons. La marge couvre le raisonnement réduit de `gpt-oss` (9 à 14 jetons mesurés en effort `low`) et les messages longs. Un plafond plus serré risquerait de couper des réponses valides : un tour perdu coûte plus cher que les quelques jetons économisés.

**Pourquoi couper plutôt que refuser un message trop long.** Ce cas ne survient qu'en cas de dérive d'un modèle : les messages réels font 34 à 115 caractères. Refuser la réponse ferait perdre le message **et** l'action, l'appel déjà payé, et le tour de parole, qui compte davantage avec le plafond de 2 tours (COUT-01). Refuser seulement le message rendrait l'IA muette. Redemander une réponse plus courte coûterait un appel de plus. Couper à la dernière phrase complète ne retire que la fin, presque toujours la partie qui dérive.

**Tests.**
- 269 tests `pytest` et 101 tests Django, tous verts.
- Nouveaux tests :
  - paramètres envoyés à chaque famille de modèles Groq et à OpenRouter ;
  - réponse coupée comptée (budget, suivi, badge), journalisée, puis remplacée par le modèle suivant ;
  - coupe à la dernière phrase complète, guillemets français, nombre à virgule, fin de phrase trop précoce, mot géant, message de 500 caractères intact, action conservée ;
  - même règle pour le message de l'humain ;
  - consigne de longueur dans le prompt.
- Les nouveaux tests échouent sur le code précédent.

**Mesures.**

| Preuve | Avant | Après |
|---|---|---|
| `agents_sorties_non_controlees.py`, message d'IA le plus long publié | 10 000 caractères | 496 caractères (`[non reproduit]`) |
| `cout02_sortie_reelle.py`, `openai/gpt-oss-120b` | 277 jetons de sortie (raisonnement 242), 1,4 s | 48 jetons (raisonnement 14), 0,4 s |
| `cout02_sortie_reelle.py`, `openai/gpt-oss-20b` | 266 jetons de sortie (raisonnement 238), 0,7 s | 35 jetons (raisonnement 9), 0,4 s |
| `cout02_sortie_reelle.py`, `qwen/qwen3.8-27b` | 43 jetons de sortie, 0,4 s | 47 jetons, 0,5 s (ce modèle ne raisonnait déjà pas) |

Toutes les réponses mesurées après correction sont du JSON valide, sans coupure (`finish_reason = stop`).

**Limites connues.**
- Les paramètres OpenRouter n'ont pas pu être vérifiés en réel : les deux modèles gratuits ont répondu 429 (quota du compte atteint). Ils suivent la documentation d'OpenRouter, qui ignore `reasoning` pour les modèles qui ne raisonnent pas. À revérifier avec `cout02_sortie_reelle.py --openrouter` quand le quota sera revenu.
- Une seule mesure par modèle : les chiffres donnent un ordre de grandeur, pas une moyenne.

---

### `fix(COUT-01): add two rounds limit for debate and a token budget by game`

**Problème.** Le débat de jour ne s'arrêtait qu'à la fin des 180 s, ou si tous les joueurs passaient leur tour. Dès que l'humain était éliminé, plus rien ne ralentissait la boucle : les IA se répondaient à la vitesse du fournisseur. Un seul débat coûtait environ 300 appels et 1,5 million de jetons, de quoi épuiser le quota gratuit partagé par tous les joueurs.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Plafond du débat | `engine/day.py`, `engine/models.py` | Au plus 2 tours de parole par joueur et par jour (`DEBATE_MAX_ROUNDS`). Le temps n'est plus qu'une limite de sécurité. Le nombre d'appels aux IA ne dépend plus de leur vitesse. |
| Droit de réponse | `engine/day.py`, `game/providers.py` | Après le dernier tour, l'humain vivant reçoit un droit de réponse si quelqu'un a parlé depuis sa dernière intervention (consigne « Droit de réponse : dernier mot avant le vote »). Ce tour ne coûte aucun appel aux IA. |
| Budget de jetons | `agents/client.py`, `game/providers.py` | `TokenBudget` et `BudgetedClient` : un budget par partie (150 000 jetons par défaut). Une fois épuisé, aucun appel ne part et les IA passent leur tour ou reçoivent un vote par défaut. L'exception `TokenBudgetExceeded` est distincte des pannes : le bandeau « IA injoignables » ne s'allume pas. |
| Configuration | `config/settings.py`, `game/session.py`, `.env.example`, `render.yaml`, `README.md` | Réglage `AI_TOKEN_BUDGET`, lu et validé dans `settings.py` (`env_int`) : une valeur absente, invalide ou négative revient à la valeur par défaut avec un avertissement, au lieu d'empêcher les parties de démarrer. Le budget est transmis explicitement à `build_ai_provider`. Documenté dans `.env.example`, `render.yaml` et le README. |
| Information du joueur | `game/session.py`, `play.html`, `play.js` | Bandeau rouge explicatif, refermable (fermeture mémorisée pour l'onglet), et badge permanent « 📉 Limite IA atteinte » jusqu'à la fin de la partie. Si le budget s'épuise la nuit, l'affichage attend le lever du jour, pour ne pas révéler qu'une IA (sorcière ou loup) vient de jouer. Le calcul est sans effet de bord : `RouterProvider` note le moment du premier refus, et l'état envoyé au navigateur en déduit l'affichage. |
| Affichage du débat | `game/session.py`, `play.html`, `play.js` | La pastille affiche « Débat · tour 1/2 », « tour 2/2 », puis « droit de réponse », au lieu d'un compte à rebours de 3 min devenu trompeur. Le temps maximal restant est en infobulle. |
| Exploitation | `game/providers.py` | Avertissement unique dans les journaux du serveur quand le budget d'une partie est épuisé (jetons consommés et limite, sans contenu de message). |

**Tests.**
- 250 tests `pytest` et 100 tests Django, tous verts.
- Nouveaux tests sur le plafond du débat, le droit de réponse, le budget, son branchement, l'avertissement unique, le moment d'épuisement, l'affichage différé la nuit, la validation de la configuration et la consigne du droit de réponse.
- Les tests du plafond échouent sur l'ancien code : débat sans fin, paramètre inconnu.
- Vérification dans un navigateur avec un budget de 0 jeton (aucun appel réel n'est parti) : bandeau, badge, fermeture mémorisée après rechargement, pastille « tour 1/2 ».

**Mesures** (`audit/preuves/scripts/`) :

| Preuve | Avant | Après |
|---|---|---|
| `cout01_debat_sans_plafond.py` (humain mort, 0,6 s par appel) | 301 appels, ≈ 1 558 000 jetons | 10 appels, ≈ 14 000 jetons |
| `cout_mesure_partie.py 20 0.6`, appels par partie | 51 | 26 |
| `cout_mesure_partie.py 20 0.6`, jetons d'entrée par partie | 80 556 | 38 881 |
| `cout_mesure_partie.py 20 3`, appels par partie | 42 | 26 |

**Limites connues.**
- Le budget est par partie, pas global : voir COUT-06 ci-dessus.
- La valeur de 150 000 jetons s'appuie sur des parties simulées. Elle est à recaler sur des parties réelles via l'admin des coûts, notamment pour les jetons de raisonnement des modèles `gpt-oss`.
