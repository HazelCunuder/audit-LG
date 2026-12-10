# Suivi des correctifs P3 — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](REPARTITION_TACHES.md) pour le bloc P3 (conformité, interface et règles) :

1. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `fix(RGPD-02): compléter les coordonnées de l'hébergeur`

**Problème.** L'article 1-1 de la LCEN impose l'adresse et le téléphone de l'hébergeur ; la première version des mentions légales ne donnait que son nom.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Mentions légales | `game/templates/game/legal.html` | Adresse et téléphone de Render Services, Inc., vérifiés dans les conditions d'utilisation de Render (version du 10 juillet 2026, section 8). |

**Tests.** Le test de la page vérifie la présence de l'adresse et du téléphone.

---

### `docs(RGPD-03, RGPD-05, FON-10): consigner les décisions du studio`

**Objet.** Reporter dans le code les décisions du studio du 9 décembre 2026, attendues par trois correctifs :
- âge minimum de 15 ans ([RGPD-05](RAPPORT_AUDIT.md#rgpd-05)) ;
- victoire des loups en supériorité stricte ([FON-10](RAPPORT_AUDIT.md#fon-10)) ;
- `data_collection: deny` conservé sur OpenRouter, au prix de moins de modèles gratuits ([RGPD-03](RAPPORT_AUDIT.md#rgpd-03)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Commentaires | `agents/client.py`, `config/settings.py`, `engine/victory.py` | Les mentions « à confirmer par le studio » sont remplacées par la décision et sa date. |

---

### `fix(RGPD-01): suivre l'effacement de RGPD-04 et la limite par IP de SEC-02`

**Problème.** Relecture prévue par la répartition : la page de confidentialité devait suivre les corrections de P1. Elle annonçait encore une conservation « jusqu'à une nouvelle partie », et ne disait rien de l'adresse IP gardée pour limiter les parties.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Conservation | `game/templates/game/privacy.html` | Partie effacée dès l'abandon (bouton, page quittée depuis 30 s, partie de plus de 45 min, trois tours sans réponse) ; partie terminée gardée 10 minutes. |
| Adresse IP | `game/templates/game/privacy.html` | Gardée 1 heure en mémoire pour limiter les parties par adresse, sur la base de l'intérêt légitime (art. 6.1.f) ; journaux sans pseudo, message ni IP. |
| Droits | `game/templates/game/privacy.html` | Effacement par « Abandonner » ou en quittant la page. |

**Tests.** Les durées affichées sont reliées aux constantes du code : un changement de durée sans mise à jour de la page fait échouer le test.

Le test compare les durées affichées aux constantes, pas au comportement réel de l'effacement.

---

### `test(IA-01): la preuve lit l'annonce de vote publiée par le moteur`

**Problème.** `agents_sorties_non_controlees.py` reconstruisait lui-même l'annonce des votes : il ne pouvait pas voir la correction d'IA-01.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Preuve | `audit/preuves/scripts/agents_sorties_non_controlees.py` | Le scénario est rejoué avec `GameEngine`, et l'annonce lue est celle que publie le moteur. |

**Mesures.** Votes signalés « par défaut » : 0 sur 6 avant (`3a840ed`), 6 sur 6 après.

---

### `fix(QUAL-17): pages d'erreur 404 et 500 aux couleurs du jeu, et favicon`

**Problème.** Pages d'erreur 404 et 500 par défaut de Django, sans favicon ([QUAL-17](RAPPORT_AUDIT.md#qual-17)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Pages d'erreur | `game/templates/404.html`, `game/templates/500.html` | Sur la base de `game/base.html`. La page 500 ne dépend pas du contexte de requête, qui peut manquer en cas d'erreur. |
| Favicon | `game/static/game/favicon.svg`, `game/templates/game/base.html` | Favicon SVG déclaré dans le gabarit de base. |

**Tests.** URL inconnue avec DEBUG désactivé, vue `server_error`, favicon trouvé par `collectstatic`.

---

### `fix(QUAL-19): interdire aux IA de parler à la place d'un autre joueur`

**Problème.** En partie réelle, une IA a écrit une réplique attribuée à un autre joueur (« ventriloquie », [QUAL-19](RAPPORT_AUDIT.md#qual-19)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Prompt | `agents/prompts.py` | Consigne du bloc général : parler uniquement en son nom, pas de « Sarah : … », reprendre les propos des autres au discours indirect. |

**Tests.** Consigne présente dans le prompt assemblé. Ce commit devait être fusionné après FON-09 (P2), qui touche le même fichier.

**Limites connues.** La fréquence du phénomène reste à mesurer avec les journaux prévus par QUAL-01 (P1).

---

### `fix(QUAL-13): corriger les formulations figées des prompts`

**Problème.** Le rôle de loup supposait l'allié toujours vivant, et les actions autorisées étaient données en syntaxe Python (« Actions autorisées : [] ») ([QUAL-13](RAPPORT_AUDIT.md#qual-13)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Rôle de loup | `agents/prompts.py` | « Tant que ton allié loup est en vie… Si ton allié est mort, tu choisis seul la victime. » |
| Consigne d'action | `agents/provider.py` | Actions décrites en français avec la valeur exacte attendue (« "day_vote" (voter pour éliminer un joueur) ») ; sans action, `"action"` doit valoir `null`. |

**Tests.** Fragment de rôle, rendu de la consigne avec et sans action. Ce commit devait être fusionné après FON-09 (P2).

**Effet de bord.** Le faux LLM de `cout_mesure_partie.py` cherchait l'ancienne formulation : la mesure de coût a été faussée jusqu'à sa correction par P4 (`56ec8dd`).

---

### `fix(QUAL-15): définir prénoms et genre grammatical en un seul endroit`

**Problème.** Prénoms des IA et liste des prénoms féminins étaient maintenus dans deux fichiers : un nouveau prénom aurait reçu l'accord masculin sans qu'aucun test n'échoue ([QUAL-15](RAPPORT_AUDIT.md#qual-15)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Source unique | `engine/roster.py`, `agents/prompts.py` | `GENRES` devient la source unique. `PRENOMS` et `FEMININE_NAMES` en sont dérivés, et `agents/prompts.py` importe `FEMININE_NAMES` au lieu de le redéfinir. |

**Tests.** Chaque prénom a un genre « f » ou « m ».

---

### `docs(IA-02): capture du badge 🤖 dans le fil (vérification navigateur)`

**Objet.** Vérification au navigateur du badge ajouté par IA-02 : capture `audit/preuves/captures/ia02_badge_apres.png`.

---

### `fix(QUAL-12): afficher la liste des joueurs sur une colonne sur mobile`

**Problème.** Pseudos tronqués sur mobile dans la liste des joueurs ([QUAL-12](RAPPORT_AUDIT.md#qual-12)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Liste des joueurs | `game/templates/game/play.html` | Une colonne sous 640 px, deux jusqu'à `lg`, une dans la colonne latérale. |

**Tests et mesures.** Test de gabarit. Mesure Playwright à 390 px : « AuditVisuel (toi) » tronqué avant, aucun pseudo tronqué après. Capture `audit/preuves/captures/qual12_joueurs_390_apres.png`.

---

### `fix(QUAL-08): éviter le débordement du sélecteur de rôle entre 1024 et 1280 px`

**Problème.** Libellés du sélecteur de rôle coupés entre 1024 et 1150 px ([QUAL-08](RAPPORT_AUDIT.md#qual-08)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Sélecteur de rôle | `game/templates/game/home.html` | 2 boutons par ligne quand la page est en deux colonnes (`lg`), 4 à partir de `xl`. |

**Tests et mesures.** Test de gabarit. Mesure Playwright (Chromium), libellés qui débordent à 1024, 1100 et 1150 px : 3/4, 1/4 et 1/4 avant ; 0/4 après. Capture `audit/preuves/captures/qual08_selecteur_1024_apres.png`.

---

### `fix(FON-08): donner à la sorcière IA la mémoire de ses potions`

**Problème.** La sorcière IA ne recevait pas ses propres actions de nuit : après avoir sauvé quelqu'un, elle lisait « Personne n'est mort » sans savoir que c'était grâce à elle ([FON-08](RAPPORT_AUDIT.md#fon-08)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| État du moteur | `engine/models.py`, `engine/night.py` | `GameState.night_actions` et `record_night_action` : potions réellement utilisées, par auteur. |
| Contexte | `engine/context.py` | Champ privé `my_night_actions`, propre à chaque joueur. |
| Prompt | `agents/provider.py` | « Tes actions secrètes des nuits passées : nuit 1 : tu as sauvé Ethan avec ta potion de soin ». Le pseudo est retrouvé même si la cible est morte. |

**Tests.** Actions visibles par la sorcière seule, refus sans trace, rendu du prompt.

**Suite.** Le même format a été repris par FON-02 (P2) pour le résumé de nuit des loups.

---

### `fix(FON-07): faire tourner le premier orateur et le premier votant`

**Problème.** L'humain, créé en premier, ouvrait chaque débat sans information et votait toujours le premier ([FON-07](RAPPORT_AUDIT.md#fon-07)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Ordre de parole | `engine/day.py` | `speaking_order()` décale l'ordre des vivants selon le numéro du jour ; le jour 1 ne commence pas par l'humain. |

**Tests.** Rotation sur 4 jours, ordre réel du débat ; l'annonce de vote attendue suit le nouvel ordre. Ce commit devait être fusionné après COUT-01 (P2), qui touche le même fichier.

---

### `fix(FON-06): tirer prénoms et personnalités indépendamment`

**Problème.** Les paires prénom-personnalité étaient formées avant le mélange : chaque prénom avait toujours la même personnalité ([FON-06](RAPPORT_AUDIT.md#fon-06)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Distribution | `engine/roster.py` | Prénoms et personnalités mélangés séparément. |

**Tests.** Le test qui comptait les mélanges est remplacé : sur 50 graines, chaque prénom reçoit toutes les personnalités.

---

### `fix(FON-10): trancher et afficher les cas limites de la règle de victoire`

**Problème.** Cas limites de victoire non tranchés ni affichés : victoire du village sans survivant, loup seul contre un joueur ([FON-10](RAPPORT_AUDIT.md#fon-10)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Annonce | `engine/engine.py` | Une victoire du village sans aucun survivant est annoncée. |
| Deux joueurs en vie | `engine/engine.py` | Débat et vote, forcément à égalité, sont sautés : plus d'appels d'IA inutiles. |
| Règle | `engine/victory.py`, `game/templates/game/home.html` | Supériorité stricte des loups, affichée sur l'accueil. Décision du studio consignée ensuite (`3113c2a`). |

**Tests.** Tous morts, 1 contre 1, journée sautée, annonce unique.

---

### `fix(RGPD-05): afficher l'âge minimum pour jouer`

**Problème.** Aucune information sur l'âge minimum ([RGPD-05](RAPPORT_AUDIT.md#rgpd-05)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Réglage | `config/settings.py`, `.env.example` | `MINIMUM_AGE`, 15 ans par défaut (âge du consentement numérique en France). Valeur confirmée par le studio le 9 décembre (`3113c2a`). |
| Affichage | `game/templates/game/home.html`, `game/templates/game/privacy.html`, `game/views.py` | Sous le formulaire de l'accueil et sur la page de confidentialité. |

**Tests.** Affichage d'une valeur configurée.

---

### `fix(QUAL-07): porter le bandeau d'avertissement IA au contraste WCAG AA`

**Problème.** Le bandeau « tous les joueurs sont des IA » avait un contraste de 4,35:1, sous le seuil WCAG AA de 4,5:1 ([QUAL-07](RAPPORT_AUDIT.md#qual-07)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Couleurs | `game/styles/source.css` | `--color-blood-light` passe de `#d13a2d` à `#dc4a3c`. Le survol du bouton principal garde l'ancienne teinte (nouveau jeton `--color-blood-hover`), pour ne pas dégrader le contraste de son texte crème. |

**Tests et mesures.** Contraste calculé depuis `source.css` : 5,09:1 sur noir, 4,67:1 sur `--color-ink`.

---

### `fix(IA-02): marquer d'un badge 🤖 les messages des IA dans le fil`

**Problème.** Les messages des IA n'étaient pas marqués dans le fil de discussion ([IA-02](RAPPORT_AUDIT.md#ia-02), AI Act art. 50).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| État diffusé | `game/session.py` | Champ `is_ai` sur chaque entrée des salons. |
| Interface | `game/static/game/play.js` | Badge 🤖 (`role="img"`, `aria-label="IA"`) avant l'auteur, toujours construit en `textContent`. |
| Confidentialité | `game/templates/game/privacy.html` | Le marquage des messages est décrit. |

**Tests.** `is_ai` vrai pour une IA, faux pour l'humain et le narrateur. Capture navigateur ajoutée ensuite (`07ea768`).

---

### `fix(IA-01): signaler les votes attribués d'office dans l'annonce`

**Problème.** `fallback_used`, calculé par `collect_votes`, était ignoré : un vote tiré au sort s'affichait comme une décision du joueur, et les IA s'en servaient comme indice ([IA-01](RAPPORT_AUDIT.md#ia-01)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Annonce des votes | `engine/engine.py` | « Ines → Camille (vote par défaut) ». |

**Tests.** Annonce publique avec et sans vote par défaut. Preuve adaptée ensuite (`322205e`) : 6 votes sur 6 signalés.

---

### `fix(SEC-07): filtrer les propos haineux et publier des règles d'usage`

**Problème.** Aucune modération, ni sur le chat du joueur (qui part chez les fournisseurs sous la clé du projet), ni sur les réponses des modèles gratuits ([SEC-07](RAPPORT_AUDIT.md#sec-07)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Filtre | `agents/moderation.py` | Filtre par mots-clés sur un texte normalisé (minuscules, sans accents), mots entiers. Le vocabulaire du jeu (tuer, éliminer, mort) n'est pas filtré. |
| Chat humain | `game/providers.py` | Message refusé avec une erreur, avant d'atteindre les IA. |
| Pseudo | `game/views.py` | Pseudo haineux refusé à la création de la partie. |
| Réponses des IA | `agents/provider.py` | Message haineux masqué, action conservée. |
| Règles d'usage | `game/templates/game/legal.html`, `game/templates/game/home.html` | Règles publiées dans les mentions légales et acceptées sous le formulaire. |

**Tests.** Filtre (vrais et faux positifs), refus humain, masquage du message d'IA, pseudo, pages.

---

### `fix(RGPD-03): maîtriser les destinataires des données envoyées aux IA`

**Problème.** Pseudo et messages partaient hors UE vers des fournisseurs inconnus à l'avance (routeur `openrouter/free`), sans garantie de transfert nommée ([RGPD-03](RAPPORT_AUDIT.md#rgpd-03)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Client OpenRouter | `agents/client.py` | Chaque requête exige `provider.data_collection = deny`. Les routeurs `openrouter/free` et `openrouter/auto` sont refusés, même s'ils sont configurés. |
| Configuration | `.env.example`, `render.yaml`, `README.md` | Routeurs retirés ; modèles gratuits nommés. |
| Information | `game/templates/game/privacy.html`, `game/templates/game/home.html` | Destinataires, pays et mécanisme de transfert nommés (clauses contractuelles types, décision (UE) 2021/914) ; information sur l'accueil avant de jouer. |

**Tests.** Charge utile envoyée à OpenRouter et à Groq, routeurs refusés, configuration livrée, contenu des pages.

**Suite.** Décision du studio du 9 décembre : garder `data_collection: deny` (`3113c2a`).

---

### `fix(RGPD-02): ajouter les mentions légales et rendre le contact obligatoire`

**Problème.** Pas de mentions légales, responsable du traitement non identifié, aucun contact en production ([RGPD-02](RAPPORT_AUDIT.md#rgpd-02)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Page | `game/templates/game/legal.html`, `game/urls.py`, `game/views.py` | `/mentions-legales/` (LCEN art. 1-1) : éditeur, adresse, directeur de la publication, contact, hébergeur. |
| Liens | `home.html`, `play.html`, `privacy.html` | Lien depuis l'accueil, la partie et la page de confidentialité ; l'éditeur est nommé responsable du traitement. |
| Contrôle de déploiement | `game/checks.py`, `game/apps.py`, `config/settings.py`, `render.yaml`, `.env.example` | `game.E001` dans `check --deploy` : contact, adresse et directeur obligatoires. Le build Render échoue sans eux. |

**Tests.** Contenu de la page, liens, contrôle de déploiement. Coordonnées de l'hébergeur complétées ensuite (`7b21986`).

---

### `fix(RGPD-01): aligner la page de confidentialité sur le code`

**Problème.** La page de confidentialité contredisait le code sur 4 points : base de données, ordre des fournisseurs, rôle transmis, moyen d'effacement ([RGPD-01](RAPPORT_AUDIT.md#rgpd-01)).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Page | `game/templates/game/privacy.html` | Base de suivi des coûts et son contenu ; ordre réel des fournisseurs (Groq, puis OpenRouter en repli) ; cas où le rôle du joueur est transmis ; moyen d'effacement exact ; date de mise à jour. |

**Tests.** La page ne contredit plus le comportement du code. Page reprise ensuite pour suivre RGPD-04 et SEC-02 (`12ec7c6`).
