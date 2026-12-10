# Contre-audit — 10 décembre 2026

Ce document vérifie ce que sont devenus les 51 constats de [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) et liste ce qui reste à faire.

**Code vérifié** : `feat/correction-alex`, commit `5a0b172`, qui contient `dev` (`3178845`), donc les corrections fusionnées des quatre blocs.

## 1. Verdict

**Le site n'est pas prêt à être mis en ligne.** Les corrections tiennent dans l'ensemble, mais SEC-10, un défaut critique introduit par la correction de SEC-02, permet à un seul visiteur de bloquer le jeu pour tous. La CI est aussi en échec.

| État des 51 constats | Nombre | Lesquels |
|---|---|---|
| ✅ Corrigés | 42 | Voir section 6 |
| 🟡 Corrigés en partie | 7 | SEC-02, RGPD-01, FON-04, QUAL-01, QUAL-03, QUAL-04, QUAL-06 |
| ❌ Inchangés | 2 | QUAL-02, QUAL-16 (décisions du studio) |

S'y ajoutent **11 constats apparus pendant la reprise**, tous ouverts (section 4).

## 2. À faire maintenant

### Avant toute fusion et toute mise en ligne

| Ordre | ID | Niveau | Action | Bloc | Effort |
|---|---|---|---|---|---|
| 1 | QUAL-04 | 🔵 | Remettre la CI au vert : 3 erreurs `ruff` et 3 tests qui dépendent du `.env` local (section 3) | P1 + P2 | 30 min |
| 2 | SEC-10 | 🔴 | Identifier le vrai visiteur derrière le proxy de Render. **Ne pas appliquer la correction prévue sans vérifier les en-têtes réels** (section 4) | P1 + P4 | 1 h 30 |
| 3 | RGPD-06 | 🟣 | Effacer réellement les adresses IP au bout d'une heure | P1 | 30 min |
| 4 | RGPD-07 | 🟣 | Ne plus écrire le pseudo du joueur dans les journaux | P2 | 15 min |
| 5 | — | — | Renseigner sur Render les variables obligatoires : `PRIVACY_CONTACT_EMAIL`, `LEGAL_PUBLISHER_ADDRESS`, `LEGAL_PUBLICATION_DIRECTOR` et au moins une clé d'IA. Le build échoue sans elles. Ajouter `DJANGO_ADMIN_URL`, sinon l'admin reste sur `/admin/` | P4 + studio | 15 min |

### Ensuite

| Ordre | ID | Niveau | Action | Bloc | Effort |
|---|---|---|---|---|---|
| 6 | COUT-06 | 🟣 | Budget quotidien global de jetons | P2 | 1 h |
| 7 | FON-11 | 🟣 | Durée fixe ou minimale des phases de nuit | P1 | 1 h + décision |
| 8 | QUAL-01 | 🟣 | Journaliser les échecs de chaque fournisseur d'IA | P1 + P2 | 45 min |
| 9 | SEC-11 | 🔵 | Remplacement littéral du pseudo | P1 | 30 min |
| 10 | FON-14 | 🔵 | Figer le bandeau « IA injoignables » la nuit | P1 | 30 min |
| 11 | FON-13 | 🔵 | Expliquer au joueur pourquoi sa partie a été coupée | P1 + P3 | 45 min |
| 12 | QUAL-03 | 🔵 | Réparer la campagne de mutation, ajouter le test manquant | P4 | 30 min |
| 13 | FON-15 | 🔵 | Les IA ne doivent plus désigner l'humain comme tel | P2 | 1 h |
| 14 | SEC-12 | 🔵 | Revoir la limite de 3 parties par heure | P1 | 15 min + décision |
| 15 | FON-04 | 🔵 | Borner aussi le dernier tour d'IA au temps de débat restant | P2 | 30 min |
| 16 | QUAL-06 | 🔵 | Mettre la documentation à jour | P4 | 15 min |
| 17 | FON-12 | ⚪ | Personnalités rédigées au masculin pour des IA féminines | P2 | 30 min |

Les niveaux et les efforts des constats ajoutés sont des propositions.

## 3. Ce qui n'a pas changé, ou seulement en partie

### ❌ Inchangés

- **QUAL-02 🟣, une seule partie pour tout le serveur.** L'état reste dans un objet global en mémoire. C'était prévu hors reprise (1 à 2 jours) : le studio doit décider.
- **QUAL-16 ⚪, pas de licence.** Il n'y a toujours aucun fichier `LICENSE` : le studio doit choisir.

### 🟡 Corrigés en partie

| ID | Ce qui est fait | Ce qui manque |
|---|---|---|
| SEC-02 🔴 | Partie sans navigateur abandonnée, durée maximale de 45 min, limite par IP | La limite par IP s'applique à tout le site derrière le proxy : c'est SEC-10 |
| RGPD-01 🟠 | Les 4 erreurs de la page sont corrigées | Deux affirmations de la page sont fausses : l'IP « oubliée » après 1 h (RGPD-06) et des journaux « sans pseudo » (RGPD-07) |
| QUAL-01 🟣 | Erreurs de la boucle de jeu et panne totale des IA journalisées, message « partie interrompue » | L'échec d'un fournisseur ne laisse aucune trace si l'autre prend le relais. Vérifié : clé Groq refusée (401), OpenRouter répond, journal vide. Ni statut HTTP, ni cause, ni durée. Aucun réglage `LOGGING` : les messages d'information ne sortent que grâce à la configuration par défaut de Daphne |
| FON-04 🔵 | Le tour de l'humain est limité au temps restant | Un tour d'IA commencé juste avant la fin peut encore dépasser de 20 s au plus (simulation : 199 s pour 180 s) |
| QUAL-03 🔵 | Lanceur unique, invariants du moteur, tests de concurrence | `qual03_tests_mutation.py` plante sur le mutant M04 depuis la fusion du P2. Sur une copie adaptée, 14 bugs sur 15 sont détectés. Le survivant : aucun test ne vérifie qu'un non-loup ne reçoit pas le salon des loups pendant la phase des loups. Pas de fuite aujourd'hui, car seuls les loups sont interrogés dans cette phase |
| QUAL-04 🔵 | CI en place : tests, `ruff`, `pip-audit`, `gitleaks` | **Elle échoue**, voir ci-dessous. La vérification de types (`mypy`) n'a pas été ajoutée |
| QUAL-06 🔵 | Variables, version de Python et limites documentées | Le README annonce 259 tests (999 aujourd'hui), l'admin de production sur `/admin/`, et une victoire « quand un camp est éliminé », contraire à la règle validée. La ligne 5 de `REPARTITION_TACHES.md` annonce 3 constats ajoutés au rapport, qui en ont été retirés |

**Détail de l'échec de la CI**
- **Sur `dev`** : 3 tests de `game/tests/test_providers.py` échouent quand `OPENROUTER_MODELS` n'est pas défini. Ils passent sur un poste dont le `.env` contient cette variable. Correction : la définir dans les tests concernés.
- **Sur `feat/correction-alex`** : 3 erreurs `ruff` viennent des tests ajoutés par `4a4a6c4` : `game/tests/test_concurrency.py:57`, `game/tests/test_hidden_information.py:101` et `tests/engine/test_invariants_many_games.py:99`.

## 4. Constats apparus pendant la reprise

### 🔴 SEC-10 — Un visiteur peut bloquer le jeu pour tous

`_client_ip` (`game/views.py`) lit l'adresse du proxy de Render, la même pour tout le monde. Après 3 parties lancées, plus personne ne peut jouer pendant une heure. **Preuve** : `sec10_limite_ip_proxy.py`, « FAILLE CONFIRMÉE ».

**La correction prévue est à revoir.** Elle consiste à prendre la **dernière** adresse de `X-Forwarded-For`. Aucune source trouvée ne confirme que c'est celle du visiteur, et des utilisateurs de Render rapportent que la dernière est celle d'un proxy. Dans ce cas, la faille resterait entière alors que les tests passeraient, car `test_client_ip.py` repose sur la même hypothèse.

- La première adresse n'est pas fiable non plus : le visiteur peut l'écrire lui-même.
- Un [guide publié par Render](https://render.com/articles/host-pocketbase-on-render) utilise `CF-Connecting-IP` pour les requêtes publiques passées par Cloudflare, et indique que Cloudflare refuse une requête qui fournit déjà cet en-tête. Il précise que ce n'est pas garanti pour toutes les requêtes.
- Dans une [discussion de 2021](https://feedback.render.com/features/p/send-the-correct-xforwardedfor), Render indique que l'adresse du visiteur est la première de la liste.

**À faire** :
1. relever les en-têtes réellement reçus par une instance Render de test, avec et sans en-tête falsifié ;
2. utiliser `CF-Connecting-IP` si le relevé confirme qu'il est présent et non falsifiable ;
3. adapter `test_client_ip.py` à ce relevé ;
4. ne pas ajouter `--proxy-headers` : Daphne retiendrait une adresse choisie par le visiteur.

### Autres constats

| ID | Niveau | Constat | Preuve | Correction |
|---|---|---|---|---|
| RGPD-06 | 🟣 | `StartLimiter._prune` (`game/session.py`) ne nettoie que l'adresse qui se présente. Celle d'un visiteur qui ne revient pas reste jusqu'au redémarrage | Horloge simulée : adresse présente 24 h plus tard | Nettoyage périodique ou minuteur, avec un test |
| RGPD-07 | 🟣 | Quand une IA désigne le joueur par son pseudo, `agents/provider.py:409` écrit ce pseudo dans le journal | Journal obtenu : « Cible « PseudoSecret » de Ines ramenée à l'identifiant human » | Ne journaliser que l'identifiant, avec un test |
| FON-11 | 🟣 | La durée de « Nuit — la sorcière » révèle ses potions : 0,60 s, 0,30 s ou 0 s (appels simulés de 0,3 s) | `fon11_duree_phase_sorciere.py` : « FAILLE CONFIRMÉE » | Durée fixe ou minimale, puis vérifier qu'une partie lente reste sous 45 min |
| COUT-06 | 🟣 | Le budget de jetons est par partie : rien ne limite la dépense d'une journée | Lecture du code | Budget quotidien calculé depuis `RoundCost` |
| SEC-11 | 🔵 | Un `\` dans le pseudo fait jeter toutes les réponses des IA (`agents/provider.py:378`). L'accueil refuse ces pseudos depuis SEC-04 : un joueur ne peut plus provoquer le défaut | `sec11_pseudo_antislash.py` : « FAILLE CONFIRMÉE », car il contourne l'accueil | `re.sub(motif, lambda m: pseudo, message)` |
| FON-14 | 🔵 | Le bandeau « IA injoignables » peut changer pendant la phase de la sorcière : il révèle qu'une IA vient d'être appelée. Seulement en cas de panne | État envoyé au joueur : `ai_down` passe de faux à vrai pendant cette phase | Le figer la nuit, comme le compteur (FON-01) |
| FON-13 | 🔵 | Un joueur dont la partie est coupée revient à l'accueil sans explication (`play.js:39` et `:206`) | Lecture du code | Transmettre la raison et l'afficher |
| SEC-12 | 🔵 | 3 parties par heure, c'est peu pour un joueur normal, et une famille ou une classe partage ce quota | Simulation du 9 décembre : partie médiane de 5 à 14 min | Limite à choisir avec le studio |
| FON-15 | 🔵 | Les IA savent qui est l'humain et le disent en jeu | Observé en réel par le P2 ; le prompt contient toujours « joueur humain » et l'identifiant `human` | Consigne et identifiants neutres |
| FON-12 | ⚪ | Personnalités rédigées au masculin, envoyées aussi à Ines et Sarah | Lecture de `agents/prompts.py` | Formulations épicènes |

FON-15 est le constat noté **FON-11 dans `SUIVI_CORRECTIFS_P2.md`**. Il est renuméroté ici, car FON-11 désigne déjà la durée de la phase de la sorcière. À reporter dans le suivi du P2.

## 5. Objectifs chiffrés du rapport

| Indicateur | Avant | Objectif | Mesuré | |
|---|---|---|---|---|
| Appels d'IA par partie | 79 | ≤ 40 | 23 | ✅ |
| Jetons d'entrée par partie | ≈ 300 000 | ≤ 100 000 | ≈ 38 000 | ✅ |
| Jetons par appel, manche 3 | 7 050 | ≤ 2 500 | 2 073 | ✅ |
| Appels pour un débat de 180 s | 301 | ≤ 10 | 10 | ✅ |
| Pire durée d'un tour d'IA | 240 s | ≤ 20 s | 20 s | ✅ |
| Pire durée d'une phase de vote | 2 400 s | ≤ 120 s | 40 s | ✅ |
| Bugs volontaires non détectés | 3 sur 14 | 0 | 1 sur 15 (copie adaptée) | ❌ |
| Avertissements `check --deploy` | 4 | 0 | 0, une fois les variables remplies | ✅ |
| Failles reproduites par `run_all.sh` | toutes | 0 | 0 | ✅ |

`run_all.sh` ne contient pas les preuves de SEC-10, SEC-11 et FON-11, qui reproduisent toujours leur faille.

**Tests** : 985 réussis et 14 échecs attendus (SEC-10, SEC-11, FON-11) avec le `.env` local ; 3 échecs sur un clone propre, comme en CI. **Dépendances** : aucune vulnérabilité connue (`pip-audit`).

## 6. Les 42 constats corrigés

| Vérification | Constats |
|---|---|
| Preuve ou mesure rejouée | SEC-01, SEC-03, SEC-04, SEC-05, SEC-08, COUT-01, COUT-02, COUT-03, COUT-05, PERF-01, RGPD-04, IA-01, FON-01, FON-02, FON-03, FON-05, FON-06, FON-09, QUAL-07, QUAL-18 |
| Site lancé en local avec les réglages de production, ou outil dédié | SEC-06 (en-têtes, cookies, redirection HTTPS), SEC-09 (`pip-audit`, versions figées), QUAL-11 (`/healthz/`) |
| Lecture du code et suite de tests | SEC-07, COUT-04, RGPD-02, RGPD-03, RGPD-05, IA-02, FON-07, FON-08, FON-10, QUAL-05, QUAL-08, QUAL-09, QUAL-10, QUAL-12, QUAL-13, QUAL-14, QUAL-15, QUAL-17, QUAL-19 |

**Réserves**
- **RGPD-03** : la page affirme que les transferts sont couverts par les clauses contractuelles types. Le rapport demandait de le confirmer auprès de Groq, OpenRouter et Render ; je n'ai trouvé aucune trace de cette confirmation dans le dépôt.
- **SEC-07** : le filtre est une courte liste de mots. L'API de modération des fournisseurs reste à évaluer.
- **QUAL-19** : la consigne est en place, mais son effet sur de vrais modèles n'est pas mesuré.

## 7. Décisions attendues du studio

1. Faut-il plusieurs parties simultanées (QUAL-02) ?
2. Quelle licence (QUAL-16) ?
3. Des nuits plus longues sont-elles acceptables pour protéger le secret de la sorcière (FON-11) ?
4. Combien de parties par heure et par adresse (SEC-12), et quel budget quotidien d'IA (COUT-06) ?
5. Quelles coordonnées mettre dans les mentions légales, et qui confirme les garanties de transfert (RGPD-03) ?

## 8. Limites de ce contre-audit

- Pas de test dans un vrai navigateur : l'affichage (QUAL-08, QUAL-12, IA-02) est jugé sur le code et les captures de l'équipe.
- Pas d'appel à de vrais modèles d'IA : les coûts et les durées sont simulés.
- Le site en ligne n'a pas été testé, et les en-têtes de Render n'ont pas été relevés.
- Les constats juridiques restent un regard technique, pas un avis juridique.
