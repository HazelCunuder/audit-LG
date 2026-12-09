# Suivi des correctifs — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](REPARTITION_TACHES.md) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise, à traiter une fois les tâches prévues terminées ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

| ID | Niveau proposé | Catégorie | Constat | Recommandation | Estimation | Origine |
|---|---|---|---|---|---|---|
| COUT-06 | 🟣 Majeure | Coûts | Aucun budget global : le budget de jetons de COUT-01 est **par partie**. Il empêche une partie de déraper, mais pas un grand nombre de parties normales d'épuiser le quota quotidien partagé (≈ 1 000 requêtes par jour et par modèle Groq, 50 par jour pour le compte OpenRouter gratuit). La limitation par IP (SEC-02) et le coupe-circuit (COUT-04) réduisent ce risque sans fixer de plafond de dépense. | Budget quotidien global, calculé à partir des jetons déjà enregistrés en base par le suivi des coûts (`monitoring`, table `RoundCost`, parties du jour). Au-delà : plus de nouvelle partie avec de vraies IA, message clair sur la page d'accueil, avertissement dans les journaux. Réglable par une variable d'environnement, comme `AI_TOKEN_BUDGET`. | 1 h | Revue de COUT-01 (9 déc. 2026) |

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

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
