# Suivi des correctifs — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](REPARTITION_TACHES.md) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise, à traiter une fois les tâches prévues terminées ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

| ID | Bloc | Niveau proposé | Catégorie | Constat | Recommandation | Correctif déjà prévu | Estimation | Origine |
|---|---|---|---|---|---|---|---|---|
| COUT-06 | P2 | 🟣 Majeure | Coûts | Aucun budget global : le budget de jetons de COUT-01 est **par partie**. Il empêche une partie de déraper, mais pas un grand nombre de parties normales d'épuiser le quota quotidien partagé (≈ 1 000 requêtes par jour et par modèle Groq, 50 par jour pour le compte OpenRouter gratuit). La limitation par IP (SEC-02) et le coupe-circuit (COUT-04) réduisent ce risque sans fixer de plafond de dépense. | Budget quotidien global, calculé à partir des jetons déjà enregistrés en base par le suivi des coûts (`monitoring`, table `RoundCost`, parties du jour). Au-delà : plus de nouvelle partie avec de vraies IA, message clair sur la page d'accueil, avertissement dans les journaux. Réglable par une variable d'environnement, comme `AI_TOKEN_BUDGET`. | Aucun : SEC-02 et COUT-04 réduisent le risque sans le couvrir | 1 h | Revue de COUT-01 (9 déc. 2026) |
| FON-11 | P2 | 🔵 Mineure | Fonctionnel (prompts, cohérence du jeu) | Les IA savent qui est l'humain et le disent en jeu. Observé en réel le 9 déc. 2026 : « Camille, tu es le seul humain : as-tu une piste stratégique à partager ? ». Ce n'est pas une fuite (le joueur sait qu'il joue contre des IA), mais c'est incohérent : en jeu, tous les joueurs sont des villageois du même village, et l'humain se retrouve désigné et mis en avant. Deux causes : le prompt système annonce « un joueur humain et d'autres agents IA » (`agents/prompts.py`, `PROMPT_GENERAL_TEMPLATE`), et l'identifiant interne `human` apparaît dans chaque prompt (« Joueurs vivants : human (Camille), ia_1 (Ines)… »). | 1. Consigne : ne jamais parler de la nature des joueurs (humain ou IA) ni s'en servir comme argument ; tous les joueurs sont des villageois. La consigne AI Act (reconnaître être une IA si on le demande sincèrement) reste inchangée. 2. Ne plus montrer l'identifiant `human` aux IA : identifiants neutres et mélangés dans les prompts (par exemple `j1` à `j6`), traduits vers les vrais identifiants quand le moteur reçoit une cible. 3. Test qui vérifie qu'aucun prompt ne contient `human` ni « humain ». | Aucun. FON-09 (P2), QUAL-13 et QUAL-19 (P3) touchent les prompts sans couvrir ce point ; SEC-04 (P4) interdit seulement le **pseudo** `human`. | 1 h | Revue de PERF-01 (9 déc. 2026) |

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `fix(PERF-01): borner la durée d'un tour d'IA`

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

### `fix(COUT-02): borner la taille des réponses des IA`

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

### `fix(COUT-01): plafonner le débat et budgéter les jetons par partie`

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
