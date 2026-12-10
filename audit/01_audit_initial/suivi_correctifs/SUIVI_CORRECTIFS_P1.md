# Suivi des correctifs P1 — jours 2 et 3

Ce document complète [`RAPPORT_AUDIT.md`](../RAPPORT_AUDIT.md) et [`REPARTITION_TACHES.md`](../REPARTITION_TACHES.md). Il liste les **correctifs à ajouter** au plan du bloc P1 (session de jeu et temps réel), trouvés en vérifiant les corrections. Même format que [`SUIVI_CORRECTIFS_P2.md`](SUIVI_CORRECTIFS_P2.md).

État vérifié le 10 décembre 2026 sur `feat/correction-alex`, après fusion de `dev` (`5a0b172`).

---

## 1. Correctifs à ajouter

Ces constats ne sont pas dans le rapport, qui reste le livrable du jour 1 : ils sont suivis ici. Les trois premiers ont déjà une preuve et un test (section 2). Niveaux et estimations sont des propositions.

| ID | Bloc | Niveau proposé | Catégorie | Constat | Recommandation | Correctif déjà prévu | Estimation | Origine |
|---|---|---|---|---|---|---|---|---|
| SEC-10 | P1 | 🔴 Critique | Sécurité · Disponibilité | Derrière le proxy de Render, `_client_ip` (`game/views.py`) lit l'adresse du proxy pour tous les visiteurs. La limite de 3 parties par IP et par heure s'applique donc à tout le site : un seul visiteur bloque le jeu pour tous pendant une heure. | Relever d'abord les en-têtes réels sur une instance Render : rien ne confirme que la dernière adresse de `X-Forwarded-For` est celle du visiteur. `CF-Connecting-IP` est la piste à vérifier (voir [SEC-10 dans le rapport de contre-audit](../../02_contre_audit/RAPPORT_CONTRE_AUDIT.md#sec-10)). Ne pas utiliser `--proxy-headers` : Daphne retient la première adresse, que le client peut forger. | Aucun : régression introduite par SEC-02 (`e5de4af`) | 1 h | Revue de SEC-02 (9 déc. 2026) |
| SEC-11 | P1 (fichier de P2) | 🔵 Mineure (🟠 Haute avant SEC-04) | Sécurité (validation des entrées) · Fonctionnel | `_replace_ids_in_message` (`agents/provider.py:378`) utilise le pseudo comme modèle de remplacement : un `\` fait jeter toutes les réponses des IA. Depuis SEC-04, l'accueil refuse ces pseudos : le défaut n'est plus atteignable par un joueur, mais il reste dans le code. | Remplacement littéral : `re.sub(motif, lambda m: pseudo, message)`, pour ne pas dépendre du seul contrôle de l'accueil. | Partiel : liste blanche de caractères de SEC-04 (P4) | 30 min | Revue des pseudos (9 déc. 2026) |
| FON-11 | P1 | 🟣 Majeure | Fonctionnel (fuite d'information) | La durée de « Nuit — la sorcière » révèle les potions restantes : 0,60 s avec deux potions, 0,30 s avec une, 0 s sans potion (appels simulés de 0,3 s). | Durée fixe ou minimale pour chaque phase de nuit, indépendante du nombre d'appels. Les nuits seront plus longues : à valider avec le studio. | Aucun : FON-01 ne fige que le compteur | 1 h + décision | Revue de FON-01 (9 déc. 2026) |
| RGPD-06 | P1 | 🟣 Majeure | RGPD (conservation) | La page de confidentialité annonce l'adresse IP « 1 heure en mémoire, puis oubliée ». Or `StartLimiter._prune` (`game/session.py`) ne nettoie que l'adresse qui se présente : celle d'un visiteur qui ne revient pas reste en mémoire jusqu'au redémarrage du serveur. Vérifié avec une horloge simulée : adresse toujours présente 24 h plus tard. | Effacer réellement chaque adresse au bout d'une heure, même sans nouvelle visite (minuteur ou nettoyage périodique). Test avec une horloge simulée. | Partiel : RGPD-01 (`12ec7c6`) a corrigé le texte de la page, pas l'effacement | 30 min | Revue de SEC-02 (9 déc. 2026), précisée le 10 déc. |
| SEC-12 | P1 | 🔵 Mineure | Disponibilité · Fonctionnel | 3 parties par heure, c'est moins que le rythme d'un joueur normal : partie médiane de 5 à 14 min (simulation du 9 déc.). Une famille ou une classe derrière la même box partage ce quota. Ce point reste vrai une fois SEC-10 corrigé. | Faire choisir la limite par le studio, en tenant compte du quota d'IA (COUT-01, COUT-06), puis adapter `DEFAULT_MAX_GAMES_PER_IP_PER_HOUR`. | Aucun | 15 min + décision | Revue de SEC-02 (9 déc. 2026) |
| FON-13 | P1 + P3 (interface) | 🔵 Mineure | Fonctionnel (interface) | Un joueur dont la partie est coupée automatiquement (inactivité, durée maximale, effacement) est renvoyé à l'accueil sans explication (`game/static/game/play.js:39` et `:206`). | Transmettre la raison de la coupure et l'afficher sur l'accueil, par un code `?erreur=` comme les autres messages. | Aucun | 45 min | Revue de SEC-02 (9 déc. 2026) |

**Ordre proposé** : SEC-10, RGPD-06, SEC-11, FON-13, puis FON-11 et SEC-12 après décision du studio.

**Identifiant en double.** `SUIVI_CORRECTIFS_P2.md` utilise aussi **FON-11**, pour un autre constat (« les IA savent qui est l'humain »). Ici, FON-11 désigne la durée de la phase de la sorcière, comme dans la preuve `fon11_duree_phase_sorciere.py` et le [rapport de contre-audit](../../02_contre_audit/RAPPORT_CONTRE_AUDIT.md#fon-11). Le constat de P2 y porte le numéro [FON-14](../../02_contre_audit/RAPPORT_CONTRE_AUDIT.md#fon-14).

---

## 2. Vérifications à faire avec ces correctifs

| Correctif | Preuve (doit afficher `[non reproduit]`) | Test, dont il faut retirer la marque « échec attendu » |
|---|---|---|
| SEC-10 | `sec10_limite_ip_proxy.py` (première partie ; la seconde montre le comportement de Daphne et restera « confirmée ») | `game/tests/test_client_ip.py` (2 tests) |
| SEC-11 | `sec11_pseudo_antislash.py` | `tests/agents/test_hostile_pseudos.py` (11 cas) |
| FON-11 | `fon11_duree_phase_sorciere.py` | `game/tests/test_hidden_information.py` (1 test) |
| RGPD-06, SEC-12, FON-13 | À écrire | À écrire |

- Ces trois preuves sont lancées par `run_all.sh`. Leurs sorties avant correction sont dans `audit/preuves/sorties/nouvelles_failles_2026-12-09.txt`.
- **FON-11** : rejouer la simulation de durée de partie. Une partie lente doit rester sous la durée maximale de 45 min (25 min au plus le 9 décembre, avant COUT-01 et PERF-01).

**Point de départ au 10 décembre** : `pytest`, qui lance désormais toute la suite, donne 985 tests réussis et 14 échecs attendus (les 14 du tableau). Les trois preuves affichent encore « FAILLE CONFIRMÉE ».

---

## 3. Points déjà réglés ou écartés

**Réglés par la fusion de `dev`**
- La page de confidentialité ne mentionnait pas l'adresse IP : corrigé par RGPD-01 (`12ec7c6`). Reste l'effacement, voir RGPD-06.
- Les erreurs inattendues de `AIActionProvider.get_action` n'étaient pas journalisées : elles le sont maintenant.
- La preuve `fon01_compteur_nuit.py` affichait toujours « FAILLE CONFIRMÉE » : elle juge maintenant la valeur affichée (`034cab9`) et donne `[non reproduit]`.

**Hypothèses réfutées le 9 décembre, à ne pas rechercher une seconde fois**
- Une partie lente dépasse 45 min : non, 25 min au plus (à revérifier après FON-11).
- Un joueur silencieux est abandonné pour inactivité : non, les boutons « Passer », « Ne rien faire » et « Laisser faire » existent.
- Le prompt d'une IA dépend des rôles secrets des autres : non, 0 différence.
- Le suivi des coûts laisse des connexions à la base ouvertes : non, 0 après 30 parties.
- Le moteur plante sur `{"action": "x"}` : vrai, mais `agents/schema.py` bloque ces réponses en amont. Ce n'est pas exploitable.
