# Rapport de contre-audit — Loup-Garou solo contre des agents IA

| | |
|---|---|
| **Client** | Studio Lanterne |
| **Dépôt audité** | `HazelCunuder/audit-LG` — branche `dev`, commit `3178845` (9 déc. 2026), qui réunit les corrections des blocs P1 à P4. Le travail de P1 non fusionné (`feat/correction-alex`, `4a4a6c4`) a aussi été rejoué. |
| **Référence** | [`RAPPORT_AUDIT.md`](../01_audit_initial/RAPPORT_AUDIT.md) (audit du 8 déc. 2026, 51 constats) et les suivis de correctifs des blocs P1 à P4 (`01_audit_initial/suivi_correctifs/`) |
| **Équipe d'audit** | Alexandre Crestien, Edilene da Silva, Flora Delacroix, Hazel Cunuder |
| **Date** | 10 décembre 2026 (fin du jour 3) |
| **Périmètre** | Vérification des 51 constats du premier audit, puis nouvel audit complet du code corrigé : sécurité, RGPD, AI Act, fonctionnel, qualité, exploitation, coûts et performances |
| **Sources** | Fusion de quatre contre-audits menés séparément (section 2), sans doublon : chaque constat n'apparaît qu'une fois, sous un identifiant unique. La correspondance avec les identifiants de chaque rapport est en section 7. |
| **Preuves** | `audit/preuves/` (preuves du premier audit) et `audit/preuves/contre_audit/scripts/` (scripts du contre-audit) |

---

## 1. Résumé du contre-audit

**Peut-on mettre le jeu en ligne en l'état ? Non, pas encore.**

Les corrections ont nettement amélioré le prototype :
- toutes les preuves du premier audit affichent `[non reproduit]` ;
- la suite de tests est passée de 259 à 896 tests ;
- `check --deploy` ne signale plus rien, aucune dépendance n'a de vulnérabilité connue ;
- une partie coûte environ 23 appels et 38 000 jetons d'entrée, contre 79 appels et 300 000 jetons ;
- aucune fuite du salon des loups ni des rôles dans le contexte des IA ;
- aucun secret dans les 206 commits de l'historique.

Sur les 51 constats du premier audit, **35 sont corrigés**, **14 le sont en partie** et **2 restent ouverts** en attente d'une décision du studio (section 3).

Le contre-audit relève **40 nouveaux constats**. La plupart ont été introduits ou révélés par les corrections. Quatre bloquent une mise en ligne :

1. **Le site en ligne tourne toujours sur la version auditée** ([SEC-13](#sec-13), critique). Le 10 décembre, il n'avait ni CSP, ni cookie `Secure`, ni `/healthz/` : les trois failles critiques du premier audit y sont exploitables.
2. **Derrière le proxy de Render, la limite de parties par IP ferme le site à tout le monde** ([SEC-10](#sec-10), critique). Trois parties lancées par n'importe qui bloquent tous les visiteurs pendant une heure. La correction évidente (`--proxy-headers`) rendrait au contraire la limite contournable.
3. **Un visiteur peut occuper le serveur en continu** ([FON-21](#fon-21), haute). Le serveur n'accueille qu'une partie à la fois. En répondant lentement sans dépasser les délais, deux adresses IP suffisent à le garder.
4. **Le quota gratuit d'IA ne permet qu'une quinzaine de parties par jour pour tout le site** ([COUT-06](#cout-06), haute). Au-delà, toutes les parties se jouent avec des IA muettes, sans que les joueurs sachent pourquoi.

S'y ajoutent 5 constats majeurs :
- la durée de la phase de la sorcière révèle ses potions ([FON-11](#fon-11)) ;
- l'adresse IP est gardée au-delà de l'heure annoncée ([RGPD-06](#rgpd-06)) ;
- le pseudo du joueur arrive dans les journaux ([RGPD-07](#rgpd-07)) ;
- la CI est rouge ([QUAL-20](#qual-20)) ;
- le coupe-circuit des IA disparaît avec la base gratuite au bout de 30 jours ([QUAL-28](#qual-28)).

**Action immédiate**, sans attendre les corrections : changer le mot de passe de l'admin de production ([SEC-17](#sec-17)), puis déployer la version corrigée ou suspendre le site ([SEC-13](#sec-13)).

### Échelle de gravité (5 niveaux, inchangée)

| Niveau | Définition | Quand corriger |
|---|---|---|
| 🔴 **Critique** | Exploitable aujourd'hui sans compétence particulière ; atteint d'autres joueurs ou la disponibilité du service pour tous | Immédiatement, avant toute mise en ligne |
| 🟠 **Haute** | Risque réel et prouvé (non-conformité légale, fuite d'information de jeu, coût ou blocage du service), sans condition particulière | Avant la publication |
| 🟣 **Majeure** | Défaut réel, mais dont l'exploitation demande une condition particulière ou dont l'impact est limité | Avant ou juste après la publication |
| 🔵 **Mineure** | Robustesse, confort de jeu, qualité ou dette technique, à faible impact | À planifier |
| ⚪ **Pas urgente** | Amélioration ou hygiène sans impact actuel | Quand le temps le permet |

### Chiffres clés

**Bilan des 51 constats du premier audit**

| État | Nombre |
|---|---|
| ✅ Corrigé (avec, pour certains, une réserve mineure) | 35 |
| 🟡 Corrigé en partie : un nouveau constat suit le reste | 14 |
| ❌ Ouvert, en attente d'une décision du studio | 2 (QUAL-02, QUAL-16) |

**Nouveaux constats**

| Niveau | Nombre | Effort estimé |
|---|---|---|
| 🔴 Critique | 2 | 1 h 30 (+ mesure en production et décision de déploiement) |
| 🟠 Haute | 2 | 4 h (+ décisions ; 1 à 2 j pour l'option multi-parties) |
| 🟣 Majeure | 5 | 3 h (+ décisions) |
| 🔵 Mineure | 22 | 15 h 40 |
| ⚪ Pas urgente | 9 | 4 h 35 |
| **Total** | **40** | **≈ 28 h 45** (hors multi-parties) |

<a id="synthese"></a>

### Tableau de synthèse

Cliquer sur un identifiant ouvre la fiche détaillée (section 8). Les identifiants continuent la numérotation du premier audit.

La colonne **Introduit par** indique le correctif des jours 2 et 3 qui a créé le défaut, avec son bloc et son commit, quand ce défaut n'existait pas dans le projet d'origine (`ac2e6ad`). « — » signale un défaut déjà présent dans le projet d'origine, y compris quand un correctif l'a laissé en partie ouvert.

| ID | Niveau | Catégorie | Constat | Recommandation | Introduit par | Estimation |
|---|---|---|---|---|---|---|
| **[SEC-10](#sec-10)** | 🔴 Critique | Sécurité · Disponibilité | Derrière le proxy, la limite de 3 parties par IP s'applique à tout le site ; avec `--proxy-headers`, elle devient contournable | Mesurer les en-têtes réels en production ; identifier le visiteur par l'en-tête de la plateforme ou en comptant les proxys depuis la droite ; test avec en-tête falsifié | SEC-02 (P1, `e5de4af`) | 1 h + mesure |
| **[SEC-13](#sec-13)** | 🔴 Critique | Sécurité · Déploiement | Le site en ligne tourne toujours sur la version auditée | Déployer la version corrigée, ou suspendre ou protéger le site | — | 30 min + décision |
| **[FON-21](#fon-21)** | 🟠 Haute | Disponibilité · Fonctionnel | Une seule partie à la fois : un joueur lent garde le serveur de 4 à 19 min ; 2 adresses IP suffisent à l'occuper en continu | Décision : file d'attente et durée maximale plus courte, ou multi-parties | — | 2 h (ou 1 à 2 j) + décision |
| **[COUT-06](#cout-06)** | 🟠 Haute | Coûts · Disponibilité | Aucun budget global : ≈ 15 parties par jour épuisent le quota gratuit, puis IA muettes pour tous | Budget quotidien global, message sur l'accueil, suivi des quotas ; décision sur une offre payante | — | 2 h + décision |
| **[FON-11](#fon-11)** | 🟣 Majeure | Fonctionnel (fuite d'information) | La durée de « Nuit — la sorcière » et le bandeau « IA injoignables » trahissent l'activité de la sorcière | Durée constante des phases de nuit ; indicateurs figés la nuit | — | 1 h + décision |
| **[RGPD-06](#rgpd-06)** | 🟣 Majeure | RGPD (conservation) | L'adresse IP, annoncée « 1 heure en mémoire », reste tant que le visiteur ne revient pas | Purger toutes les adresses expirées ; test à horloge simulée | SEC-02 (P1, `e5de4af`) ; RGPD-01 (P3, `12ec7c6`) | 30 min |
| **[RGPD-07](#rgpd-07)** | 🟣 Majeure | RGPD (journaux) | Le pseudo du joueur est écrit dans les journaux depuis FON-03, contrairement à la page de confidentialité | Journaliser seulement l'identifiant ; test qui interdit tout pseudo dans les journaux | FON-03 (P2, `4a88c7b`) | 15 min |
| **[QUAL-20](#qual-20)** | 🟣 Majeure | Qualité (CI) | CI rouge : 3 tests dépendent du `.env` local, 1 test instable, 3 erreurs `ruff` à venir avec les tests de P1 | Tests indépendants de l'environnement ; CI obligatoire avant fusion | COUT-05 (P2, `3dcb9c3`) ; QUAL-01 (P1, `eeed252`) ; SEC-06 (P4, `86c9dc2`) | 45 min |
| **[QUAL-28](#qual-28)** | 🟣 Majeure | Exploitation | La base gratuite expire après 30 jours, et avec elle le coupe-circuit des IA, qui laisse alors tout passer | Base payante ou recréation planifiée ; coupe-circuit pilotable sans base | COUT-04 (P4, `a8292b4`) | 30 min + décision |
| **[SEC-11](#sec-11)** | 🔵 Mineure | Sécurité (validation) | Le pseudo sert de modèle de remplacement dans `re.sub` (inatteignable depuis l'accueil) | Remplacement littéral | — | 15 min |
| **[SEC-12](#sec-12)** | 🔵 Mineure | Disponibilité | 3 parties par heure et par IP, c'est peu pour une famille ou une classe | Limite à fixer par le studio, réglable par variable d'environnement | SEC-02 (P1, `e5de4af`) | 15 min + décision |
| **[SEC-14](#sec-14)** | 🔵 Mineure | Sécurité · Conformité | Filtre de modération contourné (`sale_arabe`, `s4le`, espaces) et incomplet (insultes sexistes, incitation au suicide) | Modèle de modération sur les réponses des IA ; normalisation renforcée | — | 1 h 30 |
| **[SEC-15](#sec-15)** | 🔵 Mineure | Sécurité (injection) | « Le Narrateur », « Narratrice », « Maître du jeu », « MJ », « humain » sont acceptés comme pseudos | Étendre les noms réservés ; préfixer l'auteur humain dans le prompt | — | 45 min |
| **[SEC-16](#sec-16)** | 🔵 Mineure | Sécurité (admin) | Le blocage par identifiant permet de fermer l'admin à son exploitant pendant 1 h | Identifiant non trivial ; blocage combiné à l'IP une fois SEC-10 corrigé | SEC-05 (P4, `16acce1`) | 30 min |
| **[SEC-17](#sec-17)** | 🔵 Mineure | Sécurité (admin) | Un compte admin créé avant SEC-05 n'est jamais revérifié ; la documentation dit le contraire | Changer le mot de passe de production ; `ensure_admin` vérifie aussi un compte existant | — | 20 min |
| **[SEC-18](#sec-18)** | 🔵 Mineure | Sécurité (configuration) | Le build accepte l'admin sur `/admin/` et une clé secrète triviale ; HSTS limité à 1 h | Erreurs bloquantes hors DEBUG ; HSTS à 1 an après validation | — | 30 min |
| **[SEC-19](#sec-19)** | 🔵 Mineure | Sécurité (chaîne d'approvisionnement) | L'exécutable Tailwind est téléchargé à chaque build, sans version ni empreinte | Figer `TAILWIND_CLI_VERSION` ou versionner le CSS compilé | — | 15 min |
| **[PERF-02](#perf-02)** | 🔵 Mineure | Performance | L'échéance de 20 s porte sur chaque appel, pas sur le tour : jusqu'à 78 s pour un vote de loup | Échéance par tour, partagée entre relances | — | 1 h |
| **[FON-13](#fon-13)** | 🔵 Mineure | Fonctionnel (interface) | Une partie coupée automatiquement renvoie à l'accueil sans explication | Transmettre et afficher la raison | SEC-02 (P1, `e5de4af`) ; RGPD-04 (P1, `e42d4e3`) | 45 min |
| **[FON-14](#fon-14)** | 🔵 Mineure | Fonctionnel (prompts) | Les IA savent quel joueur est l'humain et le désignent en jeu | Identifiants neutres et mélangés ; consigne ; test | — | 1 h |
| **[FON-16](#fon-16)** | 🔵 Mineure | Fonctionnel (fuite d'information) | Le filtre anti-fuite laisse passer 11 paraphrases sur 13 (« Baptiste est aussi un loup-garou ») | Ne plus rappeler « Tes alliés loups » le jour, ou filtrer la dénonciation de l'allié | — | 45 min |
| **[FON-17](#fon-17)** | 🔵 Mineure | Fonctionnel | Au vote, la relance anti-fuite peut faire perdre un vote valide | Filtrer seulement pendant le débat ; garder l'action | FON-02 (P2, `35eca74`) | 15 min |
| **[FON-18](#fon-18)** | 🔵 Mineure | Fonctionnel (interface) | L'apostrophe typographique `’`, `Œ` et les lettres latines étendues font refuser le pseudo | Normaliser `’` et les tirets ; élargir la liste blanche | SEC-04 (P4, `8e687a6`) | 20 min |
| **[FON-19](#fon-19)** | 🔵 Mineure | Fonctionnel | Le tour d'une IA n'est pas borné par le temps de débat restant (199 s pour 180 s) | Échéance du tour = min(20 s, temps restant) | — | 30 min |
| **[IA-03](#ia-03)** | 🔵 Mineure | AI Act · Transparence | Coupe-circuit activé : IA scriptée sans prévenir le joueur, votes au hasard non signalés | Bandeau et badge dédiés, ou refus de lancer une partie | COUT-04 (P4, `a8292b4`) | 45 min |
| **[RGPD-08](#rgpd-08)** | 🔵 Mineure | RGPD (information) | Pages de confidentialité et de mentions légales incomplètes ou inexactes sur 5 points | Compléter et corriger, avec des tests | RGPD-01 (P3, `e86bf21`, `12ec7c6`) ; SEC-07 (P3, `fb97012`) ; SEC-05 (P4, `16acce1`) ; COUT-01 (P2, `496dff3`) | 45 min |
| **[RGPD-09](#rgpd-09)** | 🔵 Mineure | RGPD (transferts) | Clauses contractuelles types annoncées pour tous les fournisseurs, sans confirmation | Confirmer auprès de Groq, OpenRouter et Render, ou reformuler | RGPD-03 (P3, `7878399`) | 30 min + démarches |
| **[QUAL-21](#qual-21)** | 🔵 Mineure | Qualité (exploitation) | Journalisation incomplète : pas de `LOGGING` propre au projet, échec d'un fournisseur invisible si l'autre répond | `LOGGING` explicite ; journaliser chaque échec de fournisseur | — | 45 min |
| **[QUAL-22](#qual-22)** | 🔵 Mineure | Qualité (preuves et tests) | Campagne de mutation cassée, preuves obsolètes ou non fusionnées, mesures de coût du suivi P2 faussées | Réparer et fusionner les outils de vérification | COUT-03 (P2, `ba1f29c`) ; FON-03 (P2, `4a88c7b`) | 1 h 30 |
| **[QUAL-25](#qual-25)** | 🔵 Mineure | Exploitation | `/healthz/` répond 200 quand le thread de jeu est bloqué | Horodater la progression, 503 si elle s'arrête | QUAL-11 (P4, `f8f5fe0`) | 1 h |
| **[QUAL-26](#qual-26)** | 🔵 Mineure | Accessibilité | Fils de discussion `aria-live` reconstruits à chaque message (relecture complète probable) | Ajouter seulement les nouveaux messages ; test au lecteur d'écran | — | 1 h 30 |
| **[SEC-20](#sec-20)** | ⚪ Pas urgente | Sécurité (veille) | `pip-audit` non planifié, outils de développement non figés, actions GitHub en fin de vie | Exécution planifiée, versions figées, mise à jour des actions | QUAL-04 (P4, `b2a092c`) ; SEC-09 (P4, `a431f42`) | 40 min |
| **[COUT-07](#cout-07)** | ⚪ Pas urgente | Coûts | Le budget de jetons est contourné par une réponse sans champ `usage` | Compter une estimation quand `usage` manque | COUT-01 (P2, `496dff3`) | 30 min |
| **[FON-12](#fon-12)** | ⚪ Pas urgente | Fonctionnel (prompts) | Personnalités au masculin pour des IA féminines ; « ton allié loup » quand l'allié est mort | Formulations épicènes et conditionnelles | — | 30 min |
| **[FON-15](#fon-15)** | ⚪ Pas urgente | Fonctionnel (interface) | Libellés incohérents : « Nuit — la sorcière » pendant un jour, « tour » ambigu, « Le Village gagnent ! » | Corriger les libellés et l'ordre des changements de phase | FON-10 (P3, `89035d9`) ; COUT-01 (P2, `496dff3`) | 25 min |
| **[FON-20](#fon-20)** | ⚪ Pas urgente | Fonctionnel (robustesse) | Un JSON cité dans le texte est pris pour la réponse ; un message de 500 car. peut en faire 660 | Préférer le dernier objet valide ; tronquer après le remplacement | FON-05 (P2, `26c7b39`) ; COUT-02 (P2, `4eaa02a`) | 40 min |
| **[QUAL-23](#qual-23)** | ⚪ Pas urgente | Qualité (documentation) | README, documentation d'exploitation et répartition en retard sur le code | Mettre à jour | QUAL-03 (P4, `620959a`) ; QUAL-06 (P4, `16ed627`) ; QUAL-09 (P4, `9cf8434`) ; COUT-05 (P2, `3dcb9c3`) | 30 min |
| **[QUAL-24](#qual-24)** | ⚪ Pas urgente | Interface | Pages 400 et 403 de Django (styles bloqués par la CSP) ; bandeau IA hors des zones repères | Gabarits du jeu ; zone repère | SEC-06 (P4, `86c9dc2`) | 20 min |
| **[QUAL-27](#qual-27)** | ⚪ Pas urgente | Robustesse (configuration) | Une faute de frappe dans 4 variables de durée empêche le démarrage ; 4 réglages ne sont pas configurables | `env_int` partout ; réglages lus dans l'environnement | SEC-02 (P1, `e5de4af`) | 15 min |
| **[QUAL-29](#qual-29)** | ⚪ Pas urgente | Qualité | Petites incohérences : `except: pass` muets, `logger` déclaré deux fois, identifiant de partie faux dans un journal, course sur les compteurs | Corrections ponctuelles | FON-02 (P2, `35eca74`) ; QUAL-01 (P1, `eeed252`) ; RGPD-04 (P1, `e42d4e3`) | 45 min |

**Constats du premier audit restés ouverts** (décision du studio) : [QUAL-02](../01_audit_initial/RAPPORT_AUDIT.md#qual-02) (une seule partie pour tout le serveur, aggravé par [FON-21](#fon-21)) et [QUAL-16](../01_audit_initial/RAPPORT_AUDIT.md#qual-16) (pas de licence).

---

## 2. Méthode

1. **Quatre contre-audits indépendants**, menés le 10 décembre 2026 sur le même code (`dev`, `3178845`) :

   | Auteur·e | Branche | Document | Approche |
   |---|---|---|---|
   | Hazel Cunuder | `audit/contre-audit` (`82e0625`) | `RAPPORT_CONTRE_AUDIT.md` | Vérification de chaque constat avec variantes d'attaque, relecture indépendante des changements et des fusions, parties dans Chromium (Playwright, axe-core) |
   | Alexandre Crestien | `contre_audit_alex` (`41c3240`) | `CONTRE_AUDIT.md` | État des 51 constats, plan d'action par bloc, recherche documentaire sur le proxy de Render |
   | Edilene da Silva | `feat/p4-securite-outillage` (`efd4000`) | `RAPPORT_AUDIT_2.md` | Audit complet mené sans s'appuyer sur les audits précédents ; lecture des exécutions de la CI GitHub |
   | Flora Delacroix | `feat/lastAudit_Flora` (`ed7972a`) | `RAPPORT_CONTRE_AUDIT.md` | CI rejouée sur un export propre, vérification des 51 constats, relecture complète, quotas des fournisseurs, requêtes de lecture sur le site en ligne |

2. **Fusion.** Un constat relevé par plusieurs auteur·es n'apparaît qu'une fois, avec la preuve la plus forte, l'union des précisions utiles et la recommandation la plus prudente. La section 7 donne la correspondance des identifiants.
3. **Désaccords tranchés par une vérification supplémentaire** :
   - **Journaux INFO** : deux rapports les disaient perdus en production. C'est faux : Daphne, lancé sans option, règle la journalisation au niveau INFO (`daphne/cli.py`, `verbosity=1` par défaut). Ils ne sont perdus que sous `runserver` et `manage.py`. Le constat est reformulé ([QUAL-21](#qual-21)).
   - **Mutant survivant** : deux rapports trouvent 15 mutants tués sur 15, deux autres en trouvent un qui survit. Cela dépend de la façon de réécrire M04 ([QUAL-22](#qual-22)).
   - **Correction de SEC-10** : deux rapports recommandent la dernière adresse de `X-Forwarded-For`, deux autres de mesurer d'abord. La recommandation retenue impose la mesure ([SEC-10](#sec-10)).
   - **Niveaux** : quand les rapports divergeaient, le niveau retenu est justifié dans la fiche (SEC-10, COUT-06, QUAL-20, RGPD-07).
4. **Outils**, sur l'ensemble des quatre rapports :
   - `pytest` en conditions de CI (sans `.env`) et en local, couverture des branches, campagne de mutation ;
   - `ruff`, `bandit`, `makemigrations --check`, `pip-audit --require-hashes`, `check --deploy` avec les réglages de production ;
   - recherche de secrets dans l'historique ;
   - serveur Daphne local, Chromium (Playwright) et axe-core ;
   - lecture des exécutions de la CI GitHub.
5. **Aucun appel aux vrais modèles d'IA**. Sur le site en ligne, seulement deux requêtes de lecture (`/` et `/healthz/`).
6. **Gravité et estimation** : mêmes règles que le premier audit. L'effort comprend la correction et son test de non-régression.

### Résultats des contrôles automatiques

| Contrôle | Premier audit (8 déc.) | Contre-audit (10 déc.) |
|---|---|---|
| `pytest` en local (avec `.env`) | ✅ 259 tests (deux lanceurs) | ✅ 896 tests, un seul lanceur ; 985 + 14 échecs attendus avec les tests de P1 |
| `pytest` en conditions de CI | — | ❌ 3 échecs systématiques et 1 test instable ([QUAL-20](#qual-20)) ; CI GitHub rouge depuis le 9 déc. |
| Couverture (lignes / branches) | 98 % / 97 % | ✅ 98,2 % / 93,2 % |
| `ruff check .` | ⚠️ 12 remarques | ✅ Aucune sur `dev` ; ⚠️ 3 erreurs dans les tests de P1 non fusionnés |
| `makemigrations --check` | — | ✅ Aucune migration manquante |
| `check --deploy`, réglages de production | ⚠️ 4 avertissements | ✅ 0 (2 contrôles désactivés et justifiés) ; ⚠️ l'adresse d'admin par défaut n'y est qu'un avertissement ([SEC-18](#sec-18)) |
| `pip-audit --require-hashes` | ✅ 0 vulnérabilité | ✅ 0 vulnérabilité ; fichier de versions à jour et reproductible |
| `bandit` | ✅ | ✅ Remarques de faible gravité seulement (`random` hors cryptographie, 2 `try/except/pass`) |
| Secrets dans l'historique | ✅ | ✅ Aucun (206 commits) |
| SQL brut, `eval`, `mark_safe`, `innerHTML` | ✅ | ✅ Aucun |
| CSP | — | ✅ Aucune violation sur les pages du jeu et de l'admin ; ⚠️ pages 400 et 403 de Django ([QUAL-24](#qual-24)) |
| axe-core | ⚠️ 1 violation de contraste | ✅ 0 sur l'accueil, la confidentialité et les mentions légales ; ⚠️ 1 remarque « region » sur `/jouer/` |
| Campagne de mutation | ⚠️ 3 survivants sur 14 | ⚠️ Script interrompu ; une fois adapté, 14 ou 15 mutants tués sur 15 selon la réécriture de M04 ([QUAL-22](#qual-22)) |
| Site en ligne | En-têtes par défaut | ❌ Toujours la version auditée ([SEC-13](#sec-13)) |

---

## 3. Suivi des 51 constats du premier audit

Règle : un constat est « corrigé en partie » quand un reste de niveau 🔵 ou plus fait l'objet d'un nouveau constat. Une réserve ⚪ seule laisse le constat « corrigé ».

| ID | Niveau initial | État | Vérification | Reste à faire |
|---|---|---|---|---|
| [SEC-01](../01_audit_initial/RAPPORT_AUDIT.md#sec-01) | 🔴 | ✅ | `sec01_*` rejouée ; 6 variantes refusées (onglet resté ouvert, `request_id` d'un autre joueur, nouvel onglet, relance) | — |
| [SEC-02](../01_audit_initial/RAPPORT_AUDIT.md#sec-02) | 🔴 | 🟡 | Partie fantôme abandonnée (minuteur, 45 min, 3 délais manqués) | Limite par IP inopérante en production : [SEC-10](#sec-10), [SEC-12](#sec-12) |
| [COUT-01](../01_audit_initial/RAPPORT_AUDIT.md#cout-01) | 🔴 | ✅ | `cout01_*` : 301 → 10 appels ; budget par partie | Réserve : [COUT-07](#cout-07) ; budget global : [COUT-06](#cout-06) |
| [COUT-02](../01_audit_initial/RAPPORT_AUDIT.md#cout-02) | 🟠 | ✅ | Message de 10 000 car. → 496 ; limites de sortie envoyées aux deux fournisseurs | — |
| [PERF-01](../01_audit_initial/RAPPORT_AUDIT.md#perf-01) | 🟠 | 🟡 | `perf01_*` : 240 s → 20 s par appel, 2 400 s → 40 s par vote en panne totale | Échéance par appel et non par tour : [PERF-02](#perf-02) |
| [RGPD-01](../01_audit_initial/RAPPORT_AUDIT.md#rgpd-01) | 🟠 | 🟡 | Les 4 points d'origine et la date sont corrigés | Nouvelles inexactitudes : [RGPD-06](#rgpd-06), [RGPD-07](#rgpd-07), [RGPD-08](#rgpd-08) |
| [RGPD-02](../01_audit_initial/RAPPORT_AUDIT.md#rgpd-02) | 🟠 | ✅ | Sans coordonnées : 3 × `game.E001`, build bloqué ; coordonnées de l'hébergeur vérifiées | Renseigner les variables sur Render ([SEC-13](#sec-13)) |
| [RGPD-03](../01_audit_initial/RAPPORT_AUDIT.md#rgpd-03) | 🟠 | ✅ | Requête réelle : `data_collection = deny`, routeurs écartés ; décision du studio du 9 déc. | Garanties de transfert : [RGPD-09](#rgpd-09) |
| [FON-01](../01_audit_initial/RAPPORT_AUDIT.md#fon-01) | 🟠 | 🟡 | Compteur figé la nuit (`fon01_*` rejouée) | Même information par la durée de phase : [FON-11](#fon-11) |
| [SEC-03](../01_audit_initial/RAPPORT_AUDIT.md#sec-03) | 🟣 | ✅ | Refus de démarrer sans clé secrète hors DEBUG | Clé triviale acceptée : [SEC-18](#sec-18) |
| [SEC-04](../01_audit_initial/RAPPORT_AUDIT.md#sec-04) | 🟣 | 🟡 | Les 6 contournements d'origine sont refusés | Variantes du narrateur : [SEC-15](#sec-15) ; effet de bord : [FON-18](#fon-18) |
| [SEC-05](../01_audit_initial/RAPPORT_AUDIT.md#sec-05) | 🟣 | 🟡 | Validateurs, django-axes, adresse d'admin réglable | [SEC-16](#sec-16), [SEC-17](#sec-17) |
| [SEC-06](../01_audit_initial/RAPPORT_AUDIT.md#sec-06) | 🟣 | ✅ | HTTPS, HSTS, CSP et cookies `Secure` vérifiés sur un serveur en réglages de production | Pas encore en ligne : [SEC-13](#sec-13) |
| [SEC-07](../01_audit_initial/RAPPORT_AUDIT.md#sec-07) | 🟣 | 🟡 | Filtre et règles d'usage en place (chat, pseudo, réponses des IA) | [SEC-14](#sec-14) |
| [FON-02](../01_audit_initial/RAPPORT_AUDIT.md#fon-02) | 🟣 | 🟡 | Salon des loups plus envoyé le jour ; filtre de sortie actif | [FON-16](#fon-16), [FON-17](#fon-17) |
| [RGPD-04](../01_audit_initial/RAPPORT_AUDIT.md#rgpd-04) | 🟣 | ✅ | `rgpd04_*` rejouée ; propriétaire effacé ; 9 tests de purge | — |
| [COUT-03](../01_audit_initial/RAPPORT_AUDIT.md#cout-03) | 🟣 | ✅ | Historique au jour 8 : 3 968 → 1 498 jetons ; manche 3 : 7 050 → ≈ 2 080 jetons par appel | Réserve : avec des messages de 500 car. partout, un appel monte à 3 769 jetons |
| [QUAL-01](../01_audit_initial/RAPPORT_AUDIT.md#qual-01) | 🟣 | 🟡 | Mort du thread de jeu annoncée et journalisée ; alerte « IA injoignable » | [QUAL-21](#qual-21) |
| [QUAL-02](../01_audit_initial/RAPPORT_AUDIT.md#qual-02) | 🟣 | ❌ | Seul le groupe WebSocket par partie a été fait (via SEC-01) | Décision du studio ; aggravé par [FON-21](#fon-21) |
| [SEC-08](../01_audit_initial/RAPPORT_AUDIT.md#sec-08) | 🔵 | ✅ | 12 types de trames mal formées : erreur propre, connexion conservée | — |
| [SEC-09](../01_audit_initial/RAPPORT_AUDIT.md#sec-09) | 🔵 | ✅ | Versions figées avec empreintes, `pip-audit`, Dependabot | Réserve : [SEC-20](#sec-20) |
| [RGPD-05](../01_audit_initial/RAPPORT_AUDIT.md#rgpd-05) | 🔵 | ✅ | 15 ans, affiché sur l'accueil et la page de confidentialité | — |
| [IA-01](../01_audit_initial/RAPPORT_AUDIT.md#ia-01) | 🔵 | ✅ | 0 vote d'office signalé sur 6 → 6 sur 6 | — |
| [IA-02](../01_audit_initial/RAPPORT_AUDIT.md#ia-02) | 🔵 | ✅ | 12 messages d'IA sur 12 portent 🤖 dans le navigateur, sous la CSP de production | — |
| [FON-03](../01_audit_initial/RAPPORT_AUDIT.md#fon-03) | 🔵 | ✅ | 2 appels par votant ; « Sarah » et « ia_X (Sarah) » ramenés à l'identifiant | Journal : [RGPD-07](#rgpd-07) |
| [FON-04](../01_audit_initial/RAPPORT_AUDIT.md#fon-04) | 🔵 | 🟡 | Tour humain borné par le temps restant | Tour d'IA : [FON-19](#fon-19) |
| [FON-05](../01_audit_initial/RAPPORT_AUDIT.md#fon-05) | 🔵 | ✅ | 3 formats rejetés à tort → acceptés | Réserve : [FON-20](#fon-20) |
| [FON-06](../01_audit_initial/RAPPORT_AUDIT.md#fon-06) | 🔵 | ✅ | 300 parties : chaque prénom reçoit les 5 personnalités | — |
| [FON-07](../01_audit_initial/RAPPORT_AUDIT.md#fon-07) | 🔵 | ✅ | 200 parties : l'humain n'ouvre jamais les jours 1 et 2 | — |
| [FON-08](../01_audit_initial/RAPPORT_AUDIT.md#fon-08) | 🔵 | ✅ | 370 contextes de jour de la sorcière IA contiennent ses actions de nuit | — |
| [FON-09](../01_audit_initial/RAPPORT_AUDIT.md#fon-09) | 🔵 | ✅ | `fon09_*` : 0 combinaison contradictoire sur 15 | — |
| [FON-10](../01_audit_initial/RAPPORT_AUDIT.md#fon-10) | 🔵 | ✅ | « Tous morts » annoncé ; aucun appel à 1 contre 1 ; règle affichée | Réserve : [FON-15](#fon-15) |
| [COUT-04](../01_audit_initial/RAPPORT_AUDIT.md#cout-04) | 🔵 | 🟡 | Coupe-circuit relu à chaque tour, actif aussi sur une partie en cours | [IA-03](#ia-03), [QUAL-28](#qual-28) |
| [COUT-05](../01_audit_initial/RAPPORT_AUDIT.md#cout-05) | 🔵 | ✅ | Clé absente, vide ou faite d'espaces : 0 requête | Ses tests dépendent du `.env` : [QUAL-20](#qual-20) |
| [QUAL-03](../01_audit_initial/RAPPORT_AUDIT.md#qual-03) | 🔵 | 🟡 | Lanceur unique, invariants sur 300 parties, tests de concurrence (P1) | [QUAL-22](#qual-22) |
| [QUAL-04](../01_audit_initial/RAPPORT_AUDIT.md#qual-04) | 🔵 | 🟡 | CI en place : tests, `ruff`, migrations, `pip-audit`, `gitleaks` | Elle est rouge : [QUAL-20](#qual-20) |
| [QUAL-05](../01_audit_initial/RAPPORT_AUDIT.md#qual-05) | 🔵 | ✅ | Une seule boucle de partie ; `reset()` sans `getattr` | Réserve : [QUAL-29](#qual-29) |
| [QUAL-06](../01_audit_initial/RAPPORT_AUDIT.md#qual-06) | 🔵 | ✅ | README, `.env.example`, `.gitignore` complétés | Réserve : [QUAL-23](#qual-23) |
| [QUAL-07](../01_audit_initial/RAPPORT_AUDIT.md#qual-07) | 🔵 | ✅ | Contraste 4,35:1 → 5,09:1, mesuré dans le navigateur | — |
| [QUAL-08](../01_audit_initial/RAPPORT_AUDIT.md#qual-08) | 🔵 | ✅ | Libellés qui débordent : 3/4 à 1024 px → 0/4 de 390 à 1280 px | — |
| [QUAL-09](../01_audit_initial/RAPPORT_AUDIT.md#qual-09) | 🔵 | ✅ | `export_couts` et `dumpdata` testés | Le coupe-circuit dépend de la base : [QUAL-28](#qual-28) |
| [QUAL-10](../01_audit_initial/RAPPORT_AUDIT.md#qual-10) | ⚪ | ✅ | Démarrage à froid documenté et annoncé sur l'accueil | — |
| [QUAL-11](../01_audit_initial/RAPPORT_AUDIT.md#qual-11) | ⚪ | 🟡 | `/healthz/` vérifie le moteur et l'existence du thread | Thread bloqué non détecté : [QUAL-25](#qual-25) |
| [QUAL-12](../01_audit_initial/RAPPORT_AUDIT.md#qual-12) | ⚪ | ✅ | À 390 px, plus aucun pseudo tronqué | — |
| [QUAL-13](../01_audit_initial/RAPPORT_AUDIT.md#qual-13) | ⚪ | ✅ | Actions décrites en français, plus de liste Python | Réserve : [FON-12](#fon-12) |
| [QUAL-14](../01_audit_initial/RAPPORT_AUDIT.md#qual-14) | ⚪ | ✅ | `report()` supprimé ; `messages` conservé à raison (requis par l'admin : 3 erreurs `admin.E4xx` sans lui) | — |
| [QUAL-15](../01_audit_initial/RAPPORT_AUDIT.md#qual-15) | ⚪ | ✅ | Source unique `GENRES` | — |
| [QUAL-16](../01_audit_initial/RAPPORT_AUDIT.md#qual-16) | ⚪ | ❌ | Aucun fichier `LICENSE` | Décision du studio |
| [QUAL-17](../01_audit_initial/RAPPORT_AUDIT.md#qual-17) | ⚪ | ✅ | Pages 404 et 500 du jeu, sans violation de la CSP | Réserve : [QUAL-24](#qual-24) |
| [QUAL-18](../01_audit_initial/RAPPORT_AUDIT.md#qual-18) | ⚪ | ✅ | Diffusion sur événement : 63 à 102 ms, 0 message perdu | — |
| [QUAL-19](../01_audit_initial/RAPPORT_AUDIT.md#qual-19) | ⚪ | ✅ | Consigne en place | Fréquence réelle non mesurée (section 6) |

---

## 4. Points forts constatés

- **« L'IA propose, le moteur valide »** : toute mort, potion, vote ou victoire passe par `engine/actions.py`. Une proposition invalide est ignorée, ou relancée une fois avec la raison du refus.
- **Cloisonnement de l'information** :
  - le contexte de chaque IA est construit à un seul endroit ;
  - seuls les loups voient leur salon, et seulement pendant leur nuit ;
  - le compteur de jetons ne trahit plus l'activité de nuit ;
  - le joueur ne reçoit jamais le rôle d'un vivant, sauf ses alliés loups.
- **Protections web** : HTTPS imposé, HSTS, cookies `Secure` et `HttpOnly`, CSP stricte sans aucun script en ligne et compatible avec l'admin, CSRF, origine des WebSockets contrôlée, propriétaire vérifié à chaque message, trames limitées à 8 Ko.
- **Configuration de production sûre par défaut** : refus de démarrer sans clé secrète, build en échec sans mentions légales ni clé d'IA, mots de passe d'admin robustes et blocage après 5 échecs.
- **Coûts et performances maîtrisés** :
  - débat limité à 2 tours de parole ;
  - budget de jetons par partie ;
  - réponses plafonnées à 400 jetons ;
  - mode JSON ;
  - échéance et disjoncteur ;
  - coupe-circuit dans l'admin.
- **Minimisation des données** : pas de compte, pas de pistage. Les parties sont effacées à l'abandon ou 10 min après la fin, et l'adresse IP n'est jamais écrite en base.
- **Outillage** :
  - versions figées avec empreintes, Dependabot, CI avec `pip-audit` et `gitleaks` ;
  - 896 tests, invariants sur 300 parties, tests de concurrence ;
  - `/healthz/`, procédure d'exploitation documentée ;
  - fusions de branches sans perte de code, et aucun interblocage possible entre les verrous de la session (vérifié).

---

## 5. Plan de remédiation et mesures

| Lot | Constats | Effort | Vérification |
|---|---|---|---|
| **Tout de suite** | [SEC-17](#sec-17) (mot de passe de l'admin de production) ; [SEC-13](#sec-13) (déployer ou suspendre) ; variables obligatoires sur Render (mentions légales, clé d'IA, `DJANGO_ADMIN_URL`) | 1 h | `curl -I` du site : CSP présente, `/healthz/` à 200 |
| **0 — Avant toute ouverture** | [QUAL-20](#qual-20), [SEC-10](#sec-10) (après la mesure des en-têtes), [RGPD-06](#rgpd-06), [RGPD-07](#rgpd-07), [FON-11](#fon-11) | 3 h 30 | CI verte ; `sec10_*`, `fon11_*` et les échecs attendus de P1 à `[non reproduit]` ; tests d'horloge et de journaux |
| **1 — Décisions puis corrections** | [FON-21](#fon-21), [COUT-06](#cout-06), [QUAL-28](#qual-28), [SEC-12](#sec-12) | 5 h + décisions | Temps d'occupation par visiteur ; budget du jour en test ; coupe-circuit lisible sans base |
| **2 — Avant la publication** | [IA-03](#ia-03), [PERF-02](#perf-02), [FON-16](#fon-16), [FON-17](#fon-17), [FON-19](#fon-19), [SEC-14](#sec-14), [SEC-15](#sec-15), [SEC-16](#sec-16), [SEC-18](#sec-18), [SEC-19](#sec-19), [RGPD-08](#rgpd-08), [RGPD-09](#rgpd-09), [QUAL-21](#qual-21), [QUAL-22](#qual-22), [QUAL-25](#qual-25) | ≈ 11 h | Preuves du contre-audit à `[non reproduit]` |
| **3 — Juste après** | [SEC-11](#sec-11), [FON-13](#fon-13), [FON-14](#fon-14), [FON-18](#fon-18), [QUAL-26](#qual-26) | ≈ 4 h | Tests associés ; essai avec un lecteur d'écran |
| **4 — Quand le temps le permet** | [SEC-20](#sec-20), [COUT-07](#cout-07), [FON-12](#fon-12), [FON-15](#fon-15), [FON-20](#fon-20), [QUAL-23](#qual-23), [QUAL-24](#qual-24), [QUAL-27](#qual-27), [QUAL-29](#qual-29) | ≈ 4 h 30 | Tests associés |
| **Hors reprise** | Multi-parties ([QUAL-02](../01_audit_initial/RAPPORT_AUDIT.md#qual-02), [FON-21](#fon-21) option 2), licence ([QUAL-16](../01_audit_initial/RAPPORT_AUDIT.md#qual-16)) | 1 à 2 j + décisions | Décision d'architecture et de budget |

Règle commune : un commit `fix(<ID>)` par constat, avec son test et sa preuve rejouée.

### Objectifs chiffrés du premier audit : mesures au 10 décembre

| Indicateur | Avant (8 déc.) | Objectif | Mesuré (10 déc.) |
|---|---|---|---|
| Appels LLM par partie (latence de 3 s) | 79 | ≤ 40 | ✅ 23 à 24 (37 au pire cas adverse) |
| Jetons d'entrée par partie | ≈ 300 000 | ≤ 100 000 | ✅ ≈ 38 000 à 39 200 |
| Jetons par appel, manche 3 | 7 050 | ≤ 2 500 | ✅ 2 073 à 2 092 (⚠️ 3 769 avec des messages de 500 car. partout) |
| Appels pour un débat de 180 s, humain mort | 301 | ≤ 10 | ✅ 10 |
| Pire durée d'un appel d'IA | 240 s | ≤ 20 s | ✅ 20 s (⚠️ jusqu'à 78 s pour un tour complet : [PERF-02](#perf-02)) |
| Pire durée d'une phase de vote, fournisseurs en panne | 2 400 s | ≤ 120 s | ✅ 40 s |
| Bugs volontaires non détectés | 3 sur 14 | 0 | ⚠️ 0 ou 1 sur 15 selon la réécriture de M04 ([QUAL-22](#qual-22)) |
| Avertissements `check --deploy` | 4 | 0 | ✅ 0 |
| Failles reproduites par `run_all.sh` | toutes | 0 | ✅ 0 ; ❌ 3 sur les preuves de P1 hors `run_all.sh` (SEC-10, SEC-11, FON-11) |

**Correction des mesures publiées.** Les mesures « par partie » de COUT-01 et COUT-03 dans `01_audit_initial/suivi_correctifs/SUIVI_CORRECTIFS_P2.md` ont été faites avec un script de mesure cassé depuis QUAL-13 (réparé le 9 déc., `56ec8dd`). Les chiffres ci-dessus les remplacent. La fenêtre d'historique de COUT-03 change peu de chose sur une partie réelle de 2 ou 3 manches (39 266 → 39 216 jetons) ; le gain vient du prompt système condensé.

---

## 6. Limites du contre-audit et questions pour le studio

**Limites**
- **Fournisseurs d'IA** : aucun appel réel. Le fournisseur de secours n'a pas été vérifié en conditions réelles : le 9 décembre, ses 2 modèles gratuits ont répondu 429, et `data_collection: deny` pourrait exclure tout hébergeur gratuit. La fréquence réelle des écarts des modèles (fuites, ventriloquie, JSON mal formé) n'est pas mesurée. Il est recommandé de jouer une dizaine de parties réelles avant la publication.
- **Quotas** : lus dans la documentation de Groq le 10 décembre (200 000 jetons et 1 000 requêtes par jour et par modèle). Une baisse annoncée par un blog pour le 14 décembre n'est pas confirmée. Les en-têtes `x-ratelimit-*` des réponses réelles font foi.
- **Hébergeur** : le comportement du proxy de Render et de Cloudflare devant lui n'est pas documenté officiellement, et les sources se contredisent. L'expiration de la base gratuite et son effet sur le build sont déduits de la documentation.
- **Interface** : Chromium seulement. Pas de test avec un lecteur d'écran ([QUAL-26](#qual-26) vient de la lecture du code), ni sous Safari pour `connect-src 'self'` en `wss:`.
- **Juridique** : regard technique, pas un avis juridique.
- **Charge** : aucun test de charge ; un seul processus sur une instance gratuite.
- **Scripts** : ceux d'Edilene da Silva, cités dans son rapport, ne sont pas versionnés ; ses constats sont repris avec leurs mesures.

**Questions pour le studio**
1. Déployer la version corrigée maintenant, ou suspendre le site d'ici là ([SEC-13](#sec-13)) ?
2. Une partie à la fois avec file d'attente, ou plusieurs parties simultanées ([FON-21](#fon-21), [QUAL-02](../01_audit_initial/RAPPORT_AUDIT.md#qual-02)) ?
3. Quel budget quotidien d'IA, et faut-il une offre payante ([COUT-06](#cout-06)) ? Quelle limite de parties par visiteur ([SEC-12](#sec-12)) ?
4. Base de données payante, ou recréation tous les 30 jours ([QUAL-28](#qual-28)) ?
5. Des nuits de durée fixe, donc un peu plus longues ([FON-11](#fon-11)) ?
6. Coupe-circuit activé : continuer avec une IA scriptée annoncée, ou refuser de lancer une partie ([IA-03](#ia-03)) ?
7. Une vraie modération, au prix d'un appel de plus par message ([SEC-14](#sec-14)) ?
8. Qui confirme les garanties de transfert auprès des fournisseurs ([RGPD-09](#rgpd-09)) ? Quelle licence ([QUAL-16](../01_audit_initial/RAPPORT_AUDIT.md#qual-16)) ?

---

## 7. Index des preuves et correspondance des identifiants

### Preuves

| Preuve | Constats | Où |
|---|---|---|
| Preuves du premier audit (`run_all.sh`, `qual03_tests_mutation.py`) | Section 3 | `audit/preuves/scripts/` |
| `sec10_limite_ip_proxy.py`, `sec11_pseudo_antislash.py`, `fon11_duree_phase_sorciere.py` | SEC-10, SEC-11, FON-11 | Branche `contre_audit_alex` (`audit/preuves/scripts/`) |
| `test_client_ip.py`, `test_hostile_pseudos.py`, `test_hidden_information.py`, `test_concurrency.py`, `test_invariants_many_games.py` (14 échecs attendus) | SEC-10, SEC-11, FON-11 | Branche `contre_audit_alex` |
| Scripts du contre-audit, par domaine : `securite/`, `ia_couts/`, `rgpd_interface/`, `qualite/`, `revue/` (mode d'emploi dans leur `README.md`) | La plupart des nouveaux constats (cités dans les fiches) | `audit/preuves/contre_audit/scripts/`, branches `audit/contre-audit` et `contre_audit_alex` |
| CI rejouée sur un export propre (`git archive HEAD`, sans `.env`) | QUAL-20 | Commande dans la fiche |
| Mesures de coût avec et sans fenêtre d'historique (`cout_mesure_partie.py 40 3`) | Section 5, QUAL-22 | Commande dans la section 5 |

### Correspondance des identifiants

Les quatre rapports utilisaient des numérotations différentes, parfois incompatibles (Edilene da Silva repartait de 01). Identifiants retenus ici :

| ID retenu | Hazel | Alexandre | Edilene | Flora | Suivis P1/P2 |
|---|---|---|---|---|---|
| SEC-10 | SEC-10 | SEC-10 | SEC-01 | SEC-10 | SEC-10 (P1) |
| SEC-11 | — | SEC-11 | — | SEC-11 | SEC-11 (P1) |
| SEC-12 | — | SEC-12 | — | SEC-12 | SEC-12 (P1) |
| SEC-13 | — | — | — | SEC-13 | — |
| SEC-14 | SEC-07 (partiel) | réserve SEC-07 | SEC-04 | SEC-14 | — |
| SEC-15 | SEC-04 (partiel) | — | — | — | — |
| SEC-16 | SEC-11 | — | SEC-05 | — | — |
| SEC-17 | SEC-12 | — | — | — | — |
| SEC-18 | SEC-13 | — | SEC-02, SEC-05 (HSTS) | — | — |
| SEC-19 | — | — | SEC-03 | — | — |
| SEC-20 | SEC-14 | QUAL-04 (mypy) | QUAL-07 (actions) | — | — |
| COUT-06 | COUT-06 | COUT-06 | — | COUT-06 | COUT-06 (P2) |
| COUT-07 | COUT-07 | — | — | — | — |
| PERF-02 | PERF-01 (partiel) | — | — | — | — |
| FON-11 | FON-13 | FON-11, FON-14 | — | FON-11 | FON-11 (P1) |
| FON-12 | FON-12, QUAL-13 (reste) | FON-12 | — | FON-12 | FON-12 (P2) |
| FON-13 | — | FON-13 | — | FON-13 | FON-13 (P1) |
| FON-14 | FON-11 | FON-15 | FON-02 | FON-14 | FON-11 (P2) |
| FON-15 | FON-15 | — | — | FON-15 | — |
| FON-16 | FON-02 (partiel) | — | — | — | — |
| FON-17 | FON-14 | — | — | — | — |
| FON-18 | — | — | — | FON-17 | — |
| FON-19 | FON-04 (partiel) | FON-04 (partiel) | — | — | — |
| FON-20 | FON-16 | — | — | — | — |
| FON-21 | — | — | FON-01 | — | — |
| IA-03 | IA-03 | — | IA-01 | FON-16 | — |
| RGPD-06 | RGPD-06 (point 2) | RGPD-06 | — | RGPD-06 | RGPD-06 (P1) |
| RGPD-07 | RGPD-06 (point 1) | RGPD-07 | — | RGPD-07 | — |
| RGPD-08 | RGPD-06 (points 3 à 5) | — | RGPD-01 | RGPD-08, QUAL-23 (en partie) | — |
| RGPD-09 | réserve RGPD-03 | réserve RGPD-03 | limites | — | — |
| QUAL-20 | QUAL-20 | QUAL-04 (partiel) | QUAL-01 | QUAL-20, COUT-07 | — |
| QUAL-21 | QUAL-23 (en partie) | QUAL-01 (partiel) | QUAL-02 | QUAL-21 | — |
| QUAL-22 | QUAL-22 | QUAL-03 (partiel) | QUAL-01 (en partie) | QUAL-22 | — |
| QUAL-23 | QUAL-24 | QUAL-06 (partiel) | — | QUAL-23 | — |
| QUAL-24 | QUAL-25 | — | — | — | — |
| QUAL-25 | QUAL-21 | — | — | — | — |
| QUAL-26 | — | — | QUAL-03 | limites | — |
| QUAL-27 | SEC-10 (aggravant) | — | QUAL-05 | QUAL-23 (en partie) | — |
| QUAL-28 | — | — | QUAL-04 | — | — |
| QUAL-29 | QUAL-23 (en partie) | — | QUAL-07 | — | — |

---

## 8. Constats détaillés

Chaque fiche indique le niveau, la catégorie, l'origine (rapports qui l'ont relevé), la preuve, l'impact, la recommandation et l'estimation. Les chemins de scripts `securite/…`, `ia_couts/…`, `rgpd_interface/…`, `qualite/…` et `revue/…` sont relatifs à `audit/preuves/contre_audit/scripts/`.

<a id="sec-10"></a>

### 🔴 SEC-10 — Derrière le proxy, la limite par IP ferme le site à tous
**Niveau** : Critique · **Catégorie** : Sécurité (déni de service) · Disponibilité · **Origine** : les quatre rapports et le suivi P1 ; régression du correctif de SEC-02 (`e5de4af`)

**Constat.** `game/views.py::_client_ip` lit `REMOTE_ADDR`, et `render.yaml` lance `daphne` sans `--proxy-headers`. En production, tous les visiteurs ont l'adresse du proxy : la limite de 3 parties par IP et par heure (`game/session.py`) devient une limite de 3 parties par heure pour tout le site. Le message affiché accuse en plus le visiteur (« Trop de parties lancées depuis ta connexion »). Le site est servi derrière Cloudflare (`server: cloudflare`, observé le 10 déc.), puis le proxy de Render.

**Preuves.**
- `sec10_limite_ip_proxy.py` et `securite/sec02_ip.sh`, contre un vrai Daphne lancé comme dans `render.yaml` : visiteurs 1 à 3 acceptés, visiteurs 4 et 5 refusés sans avoir jamais joué.
- Avec `--proxy-headers`, Daphne retient la première adresse de `X-Forwarded-For`, écrite par le client : en la changeant, une même machine enchaîne autant de parties qu'elle veut.

**Impact.** Trois parties lancées par n'importe qui ferment le jeu à tous pendant une heure. La correction la plus évidente supprime au contraire la protection du quota d'IA.

**Divergence entre les rapports.** Deux rapports recommandent la **dernière** adresse de `X-Forwarded-For`, mais les sources se contredisent :
- un échange de 2021 avec Render dit que l'adresse du visiteur est la première ;
- des utilisateurs rapportent que la dernière est celle d'un proxy ;
- un guide de Render utilise `CF-Connecting-IP`.

Prendre la dernière adresse pourrait reproduire le bug, alors que `test_client_ip.py`, fondé sur la même hypothèse, passerait.

**Recommandation.**
1. Relever en production, sur une requête de test avec et sans en-tête falsifié, `REMOTE_ADDR`, `X-Forwarded-For`, `CF-Connecting-IP` et `True-Client-IP`.
2. Utiliser `CF-Connecting-IP` si le relevé confirme qu'il est toujours présent et non falsifiable. Sinon, compter les proxys connus depuis la **droite** de `X-Forwarded-For`. Jamais la première adresse.
3. N'activer cette lecture que lorsqu'une variable d'environnement indique que l'application est derrière le proxy.
4. Laisser Daphne sans `--proxy-headers`. Purger les entrées expirées ([RGPD-06](#rgpd-06)). Adapter `test_client_ip.py` au relevé, avec un test d'en-tête falsifié.

**Estimation** : 1 h + une mesure en production.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-13"></a>

### 🔴 SEC-13 — Le site en ligne tourne toujours sur la version auditée
**Niveau** : Critique · **Catégorie** : Sécurité · Déploiement · **Origine** : Flora

**Constat.** Les corrections sont dans le dépôt de l'équipe d'audit, pas dans le service déployé. Deux requêtes de lecture du 10 décembre le montrent :

| Requête | Attendu avec la version corrigée | Observé en ligne |
|---|---|---|
| `GET /` | CSP, HSTS, cookie CSRF `Secure` | Ni CSP ni HSTS ; `csrftoken` sans `Secure` |
| `GET /healthz/` | 200 | **404** |

La recommandation immédiate du premier audit (suspendre ou protéger le site) n'a pas été appliquée.

**Impact.** Les trois failles critiques du premier audit sont exploitables en ligne ([SEC-01](../01_audit_initial/RAPPORT_AUDIT.md#sec-01), [SEC-02](../01_audit_initial/RAPPORT_AUDIT.md#sec-02), [COUT-01](../01_audit_initial/RAPPORT_AUDIT.md#cout-01)), ainsi que les hautes.

**Recommandation.** Déployer la version corrigée, après [SEC-10](#sec-10), en renseignant d'abord sur Render :
- `PRIVACY_CONTACT_EMAIL`, `LEGAL_PUBLISHER_ADDRESS` et `LEGAL_PUBLICATION_DIRECTOR`, sans lesquelles le build échoue ;
- au moins une clé d'IA ;
- `DJANGO_ADMIN_URL`.

D'ici là, suspendre le service ou le protéger par mot de passe. Vérifier ensuite les en-têtes et `/healthz/` en ligne.

**Estimation** : 30 min + décision du client.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-21"></a>

### 🟠 FON-21 — Un visiteur peut occuper le serveur en continu
**Niveau** : Haute · **Catégorie** : Disponibilité · Fonctionnel · **Origine** : Edilene ; aggrave [QUAL-02](../01_audit_initial/RAPPORT_AUDIT.md#qual-02)

**Constat.** L'état de jeu est un objet unique (`game/session.py`, `session = GameSession()`). Pendant une partie, toute autre tentative est refusée (« Partie déjà en cours »). Une partie n'est abandonnée que si aucun onglet n'est ouvert depuis 30 s, après 3 délais manqués d'affilée, ou au-delà de 45 min. Un joueur qui répond juste avant chaque échéance de 75 s n'est jamais inactif.

**Preuve.** 45 parties jouées par le vrai moteur avec un « joueur lent » qui ne dépasse jamais le délai (durées ramenées à la production) :

| Rôle | Demandes à l'humain (médiane) | Occupation du serveur |
|---|---|---|
| Villageois | 3 | ≈ 4 min (max 14) |
| Sorcière | 7 | ≈ 9 min (max 16) |
| Loup | 10 | ≈ 12 min (max 19) |

Un autre visiteur a été refusé à chaque essai. Avec 3 parties par heure et par adresse, **deux adresses suffisent à occuper le serveur en continu**, et une seule avec le contournement de [SEC-10](#sec-10).

**Impact.** Même en usage normal, quelques joueurs par heure seulement. Un visiteur malveillant rend le jeu indisponible avec un navigateur et des réponses lentes. Le niveau est « haute » et non « critique » parce que la limite d'une partie à la fois est annoncée sur l'accueil.

**Recommandation.** Décision du studio :
1. **Une partie à la fois, assumée** : durée maximale de 20 à 25 min, délai humain plus court, file d'attente avec position et attente estimée, limite par visiteur une fois [SEC-10](#sec-10) corrigé.
2. **Plusieurs parties simultanées** : registre de parties, groupe par partie (déjà fait), limite globale de parties en cours pour protéger le quota ([COUT-06](#cout-06)).

**Estimation** : option 1, 2 h ; option 2, 1 à 2 j.

[↑ Retour à la synthèse](#synthese)

---

<a id="cout-06"></a>

### 🟠 COUT-06 — Aucun budget global : ≈ 15 parties par jour, puis IA muettes pour tous
**Niveau** : Haute · **Catégorie** : Coûts · Disponibilité · **Origine** : suivi P2 (9 déc.), confirmé par Hazel, Alexandre et Flora. Hazel et Alexandre le classaient « majeure » : relevé ici au vu du calcul de capacité.

**Constat.** Le budget de COUT-01 est **par partie**. Rien ne limite la consommation d'une journée, alors que les quotas gratuits sont partagés par tous les joueurs :

| Ressource (documentation de Groq, 10 déc.) | Quota | Parties possibles (≈ 40 000 jetons et 23 appels par partie) |
|---|---|---|
| Groq, jetons par jour | 200 000 × 3 modèles | **≈ 14** |
| Groq, requêtes par jour | 1 000 × 3 modèles | ≈ 125 |
| OpenRouter, compte gratuit | 50 requêtes par jour | ≈ 2 |

Le facteur limitant est le nombre de jetons par jour. Une seule adresse IP peut lancer 72 parties par jour (1 650 à 2 100 appels) : un seul visiteur assidu consomme à lui seul tout le quota.

**Impact.** Une fois le quota du jour épuisé, toutes les parties se jouent avec des IA muettes et des votes tirés au sort jusqu'au lendemain. Le joueur ne voit que « IA injoignables ».

**Recommandation.**
- Budget quotidien global, calculé depuis `RoundCost` ou par un compteur remis à zéro chaque jour, réglable par variable d'environnement.
- Au-delà, plus de nouvelle partie avec de vraies IA, et un message clair sur l'accueil.
- Lire les en-têtes `x-ratelimit-remaining-tokens` de Groq pour anticiper.
- Décision : offre payante, ou parties plus économes.

**Estimation** : 2 h + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-11"></a>

### 🟣 FON-11 — L'activité de la sorcière se lit dans la durée de sa phase et dans le bandeau d'alerte
**Niveau** : Majeure · **Catégorie** : Fonctionnel (fuite d'information) · **Origine** : suivi P1, Hazel, Alexandre et Flora ; présent dans le commit audité

**Constat.**
- La phase `NUIT_SORCIERE` dure le temps d'un appel d'IA par potion restante (`engine/night.py`). Sans potion, ou si la sorcière est morte, elle s'achève aussitôt.
- En cas de panne, le bandeau « IA injoignables » (`ai_down`) peut s'allumer pendant cette phase, ce qui révèle qu'une IA vient d'être appelée.

**Preuves.**
- `fon11_duree_phase_sorciere.py` : à décisions identiques, 0,60 s, 0,30 s et 0 s selon les potions restantes (appels simulés de 0,3 s).
- `rgpd_interface/fon01_duree.py` et `revue/witch_timing.py` : 0, 1 ou 2 appels exactement.
- `test_a_witch_without_any_potion_is_invisible` est toujours en échec attendu.

**Impact.** C'est l'information que FON-01 a retirée du compteur. Avec de vrais modèles (1 à 20 s par appel), un joueur loup sait si la sorcière vit et ce qu'il lui reste.

**Recommandation.** Une durée constante pour chaque phase de nuit, même si la sorcière est morte. Figer `ai_down` la nuit, comme le compteur. C'est une décision de jeu, puisque les nuits seront plus longues : vérifier ensuite qu'une partie lente reste sous les 45 min.

**Estimation** : 1 h + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-06"></a>

### 🟣 RGPD-06 — Adresse IP gardée au-delà de l'heure annoncée
**Niveau** : Majeure · **Catégorie** : RGPD (conservation, exactitude de l'information) · **Origine** : suivi P1, Hazel, Alexandre et Flora

**Constat.** La page de confidentialité annonce : « Ton adresse IP : 1 heure en mémoire, puis oubliée. » Or `StartLimiter._prune` ne nettoie que l'adresse qui se présente : celle d'un visiteur qui ne revient pas reste jusqu'au redémarrage du serveur.

**Preuves.** `rgpd_interface/ip_retention.py` : deux adresses toujours en mémoire 3 h après. Avec une horloge simulée : toujours là 24 h après.

**Recommandation.** Purger toutes les adresses expirées à chaque appel, ou par un nettoyage périodique, avec un test à horloge simulée. Rendre atomiques la vérification et l'enregistrement (`allowed` puis `record`), qui laissent deux lancements simultanés dépasser la limite.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-07"></a>

### 🟣 RGPD-07 — Le pseudo du joueur arrive dans les journaux
**Niveau** : Majeure (« mineure » dans un rapport, « majeure » dans deux) · **Catégorie** : RGPD (journaux) · **Origine** : Hazel, Alexandre et Flora ; introduit par FON-03

**Constat.** Depuis FON-03, `agents/provider.py::_resolve_target` journalise la cible brute choisie par une IA, souvent le pseudo du joueur. La page de confidentialité promet des journaux « sans pseudo, message ni adresse IP ». Par ailleurs, Daphne écrit par défaut un journal d'accès avec l'adresse de chaque requête : c'est aujourd'hui celle du proxy, mais ce serait celle du visiteur si `--proxy-headers` était activé.

**Preuve.** `rgpd_interface/log_pseudo.py` → `WARNING agents.provider: Cible « Camille Martin » de Amaury ramenée à l'identifiant human`.

**Impact.** Une donnée personnelle part dans les journaux de l'hébergeur, contrairement à l'information donnée au joueur.

**Recommandation.** Journaliser seulement l'identifiant retenu et l'IA concernée. Ajouter un test qui joue une partie complète et vérifie qu'aucun journal ne contient le pseudo. Décider du journal d'accès de Daphne : `--access-log /dev/null`, ou l'annoncer sur la page.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-20"></a>

### 🟣 QUAL-20 — La CI est rouge et non déterministe
**Niveau** : Majeure (les rapports allaient de « mineure » à « haute ») · **Catégorie** : Qualité (intégration continue) · **Origine** : les quatre rapports ; tests ajoutés par COUT-05

**Constat.**
- **Trois tests de COUT-05** ne passent qu'avec le `.env` du poste :
  - `BuildAIProviderTests::test_both_keys_put_groq_first_and_openrouter_as_fallback` ;
  - `BuildAIProviderTests::test_openrouter_key_only_uses_openrouter_alone` ;
  - `AIProviderKeysCheckTests::test_silent_with_one_key_or_with_the_scripted_ai`.

  `config/settings.py` charge `.env` même pendant les tests. `OpenRouterClient` n'a aucun modèle par défaut : sans `OPENROUTER_MODELS`, il est considéré comme non configuré. Effet secondaire : avec une clé OpenRouter mais sans modèle, `game.E002` affirme à tort que les clés sont vides.
- **`LoggingTests::test_automatic_abandon_reason_is_logged` est instable** (1 échec sur 3 à 6) : si l'humain, tiré au sort, meurt la première nuit, la partie finit avant l'abandon attendu.
- **`test_check_deploy_has_no_security_warning`** dépend de `FAKE_AI` hérité de l'environnement.
- **Les tests de P1** à fusionner (`4a4a6c4`) ajoutent 3 erreurs `ruff`, dans `test_concurrency.py:57`, `test_hidden_information.py:101` et `test_invariants_many_games.py:99`.
- **Une pull request a été fusionnée malgré la CI rouge** (exécution GitHub `48340826201`).

**Preuve.** `git archive HEAD` dans un dossier propre, puis `FAKE_AI=1 DJANGO_SETTINGS_MODULE=config.settings_test pytest -q` → `3 failed, 893 passed`. Avec `OPENROUTER_MODELS` défini, tout passe, sauf le test instable.

**Impact.** Une CI rouge n'est plus regardée : une vraie régression passerait inaperçue.

**Recommandation.**
- Fixer `OPENROUTER_MODELS` et `GROQ_MODELS` dans les tests.
- Ne pas charger `.env` avec les réglages de test, et fixer `FAKE_AI`.
- Imposer `human_role` dans le test de journal.
- Donner à `OpenRouterClient` des modèles par défaut, et faire nommer la variable manquante par `game.E002`.
- Corriger les 3 erreurs `ruff` avant de fusionner les tests de P1.
- Rendre la CI obligatoire avant toute fusion sur `dev` et `main`.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-28"></a>

### 🟣 QUAL-28 — La base gratuite expire, et le coupe-circuit des IA avec elle
**Niveau** : Majeure · **Catégorie** : Exploitation · **Origine** : Edilene

**Constat.** La base PostgreSQL `plan: free` expire 30 jours après sa création (`render.yaml`). Elle contient le suivi des coûts **et** le coupe-circuit (`monitoring.AISwitch`). Une fois la base supprimée :
- le coupe-circuit, faute de pouvoir lire son réglage, **laisse passer les appels** (`monitoring/killswitch.py`). Il n'existe alors plus aucun moyen de couper les IA sans redéployer ;
- chaque appel d'IA journalise une erreur d'écriture du coût ;
- le build lance `migrate` sur une base absente, ce qui devrait le faire échouer (à confirmer sur Render).

L'export est documenté (`export_couts`, QUAL-09), mais rien ne le déclenche ni ne le rappelle.

**Recommandation.** Base payante, ou recréation planifiée avec un rappel. Rendre le coupe-circuit pilotable aussi par une variable d'environnement (`AI_CALLS_ENABLED=0`), lisible sans base.

**Estimation** : 30 min + décision de budget.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-11"></a>

### 🔵 SEC-11 — Le pseudo sert de modèle de remplacement dans `re.sub`
**Niveau** : Mineure (« haute » le 9 déc., abaissé depuis SEC-04) · **Catégorie** : Sécurité (validation) · **Origine** : suivi P1, Alexandre et Flora ; présent dans le commit audité

**Constat.** `_replace_ids_in_message` passe le pseudo à `re.sub` comme modèle de remplacement : un `\` fait jeter toutes les réponses des IA, et `\g<0>` fait apparaître « human » dans le chat. Depuis SEC-04, l'accueil refuse ces pseudos : le défaut n'est plus atteignable par un joueur.

**Preuves.** `sec11_pseudo_antislash.py` : pseudo `Alex\` → 13 réponses jetées sur 13. `test_hostile_pseudos.py` : 11 échecs attendus. La ligne « accepté à l'accueil : True » de la preuve est obsolète ([QUAL-22](#qual-22)).

**Recommandation.** `re.sub(motif, lambda m: pseudo, message)`, puis lever les échecs attendus.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-12"></a>

### 🔵 SEC-12 — 3 parties par heure et par IP, c'est peu
**Niveau** : Mineure · **Catégorie** : Disponibilité · **Origine** : suivi P1, Alexandre et Flora

**Constat.** Une partie médiane dure de 5 à 14 min : un joueur enthousiaste atteint la limite en moins d'une heure, et une famille ou une classe derrière la même box la partage. `MAX_GAMES_PER_IP_PER_HOUR` n'est pas réglable par variable d'environnement. Le point reste vrai une fois [SEC-10](#sec-10) corrigé.

**Recommandation.** Faire fixer la limite par le studio, en cohérence avec [COUT-06](#cout-06) (un budget quotidien protège mieux le quota qu'une limite par IP très basse), et la rendre réglable.

**Estimation** : 15 min + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-14"></a>

### 🔵 SEC-14 — Filtre de modération contourné et incomplet
**Niveau** : Mineure · **Catégorie** : Sécurité · Conformité (modération) · **Origine** : Hazel, Edilene et Flora ; reste de SEC-07

**Constat.** `agents/moderation.py` compare une liste de mots après normalisation de la casse, des accents et des espaces. Il ne retire ni la ponctuation ni les caractères invisibles, et la liste est courte :

| Message | Bloqué ? |
|---|---|
| « sale arabe », « Heil Hitler », « négro » | ✅ oui |
| « sale_arabe », « sale.arabe », « sale-arabe », espace invisible | ❌ non |
| « s4le arabe », « sale arab3 », « n3gro », « s a l e  a r a b e » | ❌ non |
| « salope », « grosse pute », « connard » | ❌ non |
| « va te pendre », « suicide-toi » | ❌ non |

Les mentions légales annoncent pourtant que « les messages contenant des propos haineux sont refusés automatiquement ».

**Impact.** Limité côté joueur, seul humain de la partie. Le risque principal vient des **réponses des modèles gratuits**, affichées à un public de 15 ans et plus.

**Recommandation.** Un modèle de modération chez un fournisseur déjà utilisé (un modèle de garde chez Groq : disponibilité et coût à vérifier), appliqué d'abord aux réponses des IA, avec repli sur le filtre actuel. À défaut :
- normaliser chiffres, séparateurs et caractères invisibles ;
- ajouter les insultes sexistes et l'incitation au suicide.

**Estimation** : 1 h 30.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-15"></a>

### 🔵 SEC-15 — Des pseudos imitent encore le narrateur
**Niveau** : Mineure · **Catégorie** : Sécurité (injection de prompt) · **Origine** : Hazel ; reste de SEC-04

**Constat.** Les noms réservés sont comparés exactement, après normalisation. « Le Narrateur », « Narratrice », « Maître du jeu », « MJ » et « humain » sont acceptés. Le point 4 de la recommandation de SEC-04, préfixer l'auteur humain dans le prompt, n'a pas été fait.

**Preuve.** `securite/sec04_variantes.py`.

**Recommandation.** Refuser les pseudos qui **contiennent** un nom réservé (narrateur, maître du jeu, MJ, humain, organisateur). Marquer l'auteur humain dans le balisage du prompt (`<message auteur="…" joueur="humain">` ou équivalent), sans révéler sa nature aux IA ([FON-14](#fon-14)).

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-16"></a>

### 🔵 SEC-16 — L'admin peut être fermée à son exploitant
**Niveau** : Mineure · **Catégorie** : Sécurité (admin) · **Origine** : Hazel et Edilene

**Constat.** django-axes bloque par identifiant seul (`config/settings.py`), parce que l'adresse IP n'est pas fiable derrière le proxy. Quiconque connaît l'adresse de l'admin et l'identifiant peut bloquer l'exploitant pendant 1 h.

**Preuve.** `securite/sec05_variantes.py` : 5 mauvais mots de passe sur `admin` → `[200, 200, 200, 200, 429]`, puis le **bon** mot de passe → 429 pendant une heure.

**Recommandation.** Identifiant d'admin non trivial (pas `admin`). Combiner identifiant et vraie adresse IP une fois [SEC-10](#sec-10) corrigé, ou appliquer un délai progressif. Documenter le déblocage (`axes_reset_username`).

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-17"></a>

### 🔵 SEC-17 — Un compte admin créé avant SEC-05 n'est jamais revérifié
**Niveau** : Mineure, avec une action immédiate · **Catégorie** : Sécurité (admin) · **Origine** : Hazel

**Constat.** `ensure_admin` s'arrête dès que le compte existe : un mot de passe faible, créé avant le correctif, reste valable. `docs/exploitation.md` affirme à tort qu'un mot de passe faible fait échouer le build.

**Preuve.** `securite/sec05_compte_existant.py` → « admin ouvert avec le mot de passe « 1 » après un build réussi : True ».

**Recommandation.** **Changer dès maintenant le mot de passe de l'admin de production**, dont la base existait avant le correctif. Faire échouer `ensure_admin` si le mot de passe configuré ne passe pas les validateurs, même pour un compte existant. Corriger la documentation.

**Estimation** : 20 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-18"></a>

### 🔵 SEC-18 — Réglages de production acceptés à tort au build
**Niveau** : Mineure · **Catégorie** : Sécurité (configuration) · **Origine** : Hazel et Edilene

**Constat.** Le build lance `check --deploy --fail-level ERROR`, qui ne s'arrête que sur les erreurs. Il accepte donc :
- l'admin à l'adresse par défaut `/admin/` (`config.W001` n'est qu'un avertissement) ;
- une clé secrète de `" "` ou `"a"` (`security.W009`, avertissement seulement).

Le HSTS est réglé à 1 h, en attendant la validation du HTTPS.

**Recommandation.** Erreurs bloquantes hors DEBUG pour l'adresse d'admin par défaut et pour une clé de moins de 50 caractères. Passer `SECURE_HSTS_SECONDS` à 1 an une fois le site validé, et l'inscrire dans la procédure de mise en ligne.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-19"></a>

### 🔵 SEC-19 — Exécutable Tailwind téléchargé sans version figée
**Niveau** : Mineure · **Catégorie** : Sécurité (chaîne d'approvisionnement) · **Origine** : Edilene

**Constat.** `python manage.py tailwind build` télécharge à chaque build la **dernière** version de l'exécutable Tailwind, sans vérification d'empreinte, alors que les dépendances Python sont figées avec empreintes.

**Impact.** Build non reproductible, et un exécutable téléchargé puis lancé à chaque déploiement échappe aux contrôles mis en place pour le reste.

**Recommandation.** Figer `TAILWIND_CLI_VERSION`, ou versionner le CSS compilé et retirer l'étape du build.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="perf-02"></a>

### 🔵 PERF-02 — L'échéance de 20 s porte sur chaque appel, pas sur le tour
**Niveau** : Mineure · **Catégorie** : Performance · **Origine** : Hazel ; reste de PERF-01

**Constat.** `TurnDeadlineClient` donne 20 s à **chaque** appel. Un tour peut en enchaîner plusieurs : relance anti-fuite d'un loup, relance d'un vote invalide. Un vote d'IA peut prendre 39 s, et 78 s pour un loup dans le pire cas. Un serveur qui répond goutte à goutte tient 40 s, car le délai de `requests` porte sur chaque lecture.

**Preuves.** `ia_couts/perf_tour_complet.py`, `ia_couts/perf_goutte_a_goutte.py`.

**Recommandation.** Une échéance par tour de joueur, partagée entre les relances. Un délai total par requête HTTP (lecture en flux avec borne globale).

**Estimation** : 1 h.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-13"></a>

### 🔵 FON-13 — Partie coupée automatiquement : retour à l'accueil sans explication
**Niveau** : Mineure · **Catégorie** : Fonctionnel (interface) · **Origine** : suivi P1, Alexandre et Flora

**Constat.** `play.js` renvoie à l'accueil sans message quand la connexion est fermée (code 4403) ou que l'état n'est plus actif. C'est le cas en cas d'inactivité, de durée maximale, ou d'effacement 10 min après la fin : l'écran de fin disparaît alors de lui-même.

**Recommandation.** Transmettre la raison de la coupure et l'afficher sur l'accueil par un code `?erreur=`, comme les autres messages.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-14"></a>

### 🔵 FON-14 — Les IA savent quel joueur est l'humain
**Niveau** : Mineure · **Catégorie** : Fonctionnel (prompts) · **Origine** : suivi P2 (observé en réel), Hazel, Alexandre, Edilene et Flora

**Constat.** Le prompt système annonce « un agent IA qui joue au Loup-Garou avec un joueur humain et d'autres agents IA ». Chaque message liste « Joueurs vivants : human (Camille), ia_1 (Ines)… » : 5 IA sur 5, à chaque appel. En jeu réel, une IA a écrit : « Camille, tu es le seul humain : as-tu une piste stratégique à partager ? »

**Preuves.** `ia_couts/fon11_fon12.py` ; rendu du prompt réel.

**Impact.** Les IA peuvent cibler, ménager ou mettre à part le joueur pour cette raison. L'effet réel sur les votes n'est pas mesuré.

**Recommandation.**
- Identifiants neutres et mélangés à chaque partie (`j1` à `j6`), traduits à la réception, de façon compatible avec la conversion des cibles de FON-03.
- Consigne : tous les joueurs sont des villageois ; ne jamais parler de leur nature.
- Garder la consigne AI Act (reconnaître être une IA si on le demande sincèrement).
- Test : aucun prompt ne contient `human` ni « humain ».

**Estimation** : 1 h.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-16"></a>

### 🔵 FON-16 — Le filtre anti-fuite des loups est contourné par paraphrase
**Niveau** : Mineure · **Catégorie** : Fonctionnel (fuite d'information) · **Origine** : Hazel ; reste de FON-02

**Constat.** Le jour, le prompt d'un loup IA rappelle toujours « Tes alliés loups : … ». Le filtre de sortie ne reconnaît que des tournures précises : 11 paraphrases sur 13 passent, par exemple « Baptiste est aussi un loup-garou ».

**Preuve.** `ia_couts/fon02_paraphrases.py`.

**Recommandation.** Ne plus rappeler le nom de l'allié dans le prompt de jour, sauf s'il est mort. À défaut, refuser tout message public d'un loup qui associe le nom de son allié à « loup ».

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-17"></a>

### 🔵 FON-17 — Au vote, la relance anti-fuite peut faire perdre un vote valide
**Niveau** : Mineure · **Catégorie** : Fonctionnel · **Origine** : Hazel

**Constat.** Le filtre de FON-02 s'applique aussi pendant le vote (`DAY_PHASES` inclut `jour_vote`), alors que les messages de vote ne sont jamais publiés. Un loup qui vote correctement est relancé. Si la relance échoue, son vote valide est remplacé par un vote d'office, et chaque relance repart avec 20 s.

**Preuve.** `revue/wolf_retry_vote.py` → « réponse du loup au vote : None | appels LLM : 2 ».

**Recommandation.** Filtrer seulement pendant le débat. Si la relance échoue, garder l'action avec `message=None`.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-18"></a>

### 🔵 FON-18 — Des pseudos légitimes sont refusés
**Niveau** : Mineure · **Catégorie** : Fonctionnel (interface) · **Origine** : Flora ; effet de bord de SEC-04

**Constat.** La liste blanche `[A-Za-zÀ-ÖØ-öø-ÿ0-9' -]` refuse :
- `O’Neil`, avec l'apostrophe typographique que les claviers iOS et macOS insèrent seuls ;
- `Œdipe` ;
- `Łukasz` et `Đorđe` ;
- le tiret insécable de `Anne‑Marie`.

Le message d'erreur dit pourtant que « les apostrophes et les tirets » sont autorisés.

**Recommandation.** Normaliser `’` en `'` et les tirets typographiques en `-` avant la validation. Ajouter `Œœ` et le bloc latin étendu A, en gardant la comparaison par squelette ([SEC-15](#sec-15)) et le remplacement littéral ([SEC-11](#sec-11)).

**Estimation** : 20 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-19"></a>

### 🔵 FON-19 — Le tour d'une IA dépasse la fin annoncée du débat
**Niveau** : Mineure · **Catégorie** : Fonctionnel · **Origine** : Hazel et Alexandre ; reste de FON-04

**Constat.** Le tour humain est borné par le temps de débat restant, pas celui d'une IA. Un tour commencé juste avant la fin peut dépasser de 20 s, ou plus avec les relances ([PERF-02](#perf-02)).

**Preuves.** `rgpd_interface/fon04_ia.py` : débat annoncé à 2,5 s qui dure 4,0 s. Simulation : 199 s pour un débat de 180 s.

**Recommandation.** Échéance du tour d'IA = min(20 s, temps de débat restant), et ne pas lancer de tour sous un seuil minimal.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="ia-03"></a>

### 🔵 IA-03 — Coupe-circuit : IA scriptée sans prévenir le joueur
**Niveau** : Mineure · **Catégorie** : AI Act · Transparence · **Origine** : Hazel, Edilene et Flora ; correctif COUT-04

**Constat.** Quand l'exploitant coupe les appels dans l'admin, `KillSwitchProvider` répond avec l'IA scriptée de développement : 5 phrases fixes, votes au hasard, aucun poison. Rien ne l'indique à l'écran :
- le badge affiche encore le dernier modèle appelé ;
- les votes au hasard ne portent pas la mention « (vote par défaut) ».

La page de confidentialité affirme pourtant que les messages sont « générés automatiquement par des modèles de langage ».

**Recommandation.** Décision du studio : refuser de lancer une partie quand le coupe-circuit est actif, avec un message sur l'accueil ; ou afficher un bandeau « IA indisponibles : personnages scriptés », un badge « IA scriptée », et marquer ces votes comme votes par défaut.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-08"></a>

### 🔵 RGPD-08 — Pages d'information incomplètes ou inexactes
**Niveau** : Mineure · **Catégorie** : RGPD (information) · **Origine** : Hazel, Edilene et Flora

**Constat.** Outre [RGPD-06](#rgpd-06) et [RGPD-07](#rgpd-07), cinq points des pages de confidentialité et de mentions légales ne correspondent pas au fonctionnement réel :
1. **« La base garde seulement des compteurs de coût »** : la table de django-axes garde aussi l'identifiant saisi, le navigateur et l'heure de chaque échec de connexion à l'admin, jusqu'au prochain échec.
2. **Données envoyées aux fournisseurs** : la liste omet les votes du joueur, ses propositions de victime s'il est loup, et la cible transmise à la sorcière IA.
3. **« Seuls deux cookies techniques »** : le `sessionStorage` (bandeau de budget refermé, COUT-01) n'est pas mentionné. Il est strictement nécessaire, donc sans consentement, mais doit être signalé.
4. **« L'éditeur peut interrompre une partie »** : aucun outil ne le permet.
5. **Le « début » de partie** annoncé comme journalisé ne l'est jamais.

**Recommandation.** Corriger et compléter les deux pages. Ajouter une action d'admin « arrêter la partie en cours » (abandon et effacement existants), ou retirer la phrase. Purger les tentatives de connexion après le délai de blocage. Ajouter des tests qui relient les affirmations au code.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-09"></a>

### 🔵 RGPD-09 — Garanties de transfert annoncées sans confirmation
**Niveau** : Mineure · **Catégorie** : RGPD (transferts hors UE) · **Origine** : réserves de Hazel, Alexandre et Edilene sur RGPD-03

**Constat.** La page de confidentialité affirme que les transferts vers Groq, OpenRouter et Render sont couverts par les clauses contractuelles types. Le premier audit demandait de le confirmer auprès d'eux : aucune trace de cette confirmation n'existe. L'accord de traitement d'OpenRouter n'est signé qu'avec les clients « entreprise ». Aucune option de non-conservation n'est envoyée à Groq, contrairement à OpenRouter.

**Recommandation.** Obtenir et archiver les accords de traitement des trois prestataires. À défaut, reformuler la page pour le prestataire concerné. Vérifier les options de conservation proposées par Groq.

**Estimation** : 30 min + démarches auprès des prestataires.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-21"></a>

### 🔵 QUAL-21 — Journalisation incomplète
**Niveau** : Mineure · **Catégorie** : Qualité (exploitation) · **Origine** : les quatre rapports ; reste de QUAL-01

**Constat.**
- **Pas de configuration `LOGGING` propre au projet.** En production, les journaux INFO sortent grâce au réglage par défaut de Daphne (`--verbosity 1`, format horodaté) : la partie « journaux perdus » de deux rapports est donc écartée. Mais ils sont perdus sous `runserver` et dans les commandes `manage.py`, et changer l'option de lancement de Daphne suffirait à les faire disparaître.
- **L'échec d'un fournisseur ne laisse aucune trace si l'autre prend le relais.** Vérifié : clé Groq refusée (401), OpenRouter répond, journal vide. Aucun statut HTTP, cause ni durée n'est journalisé.

**Preuves.** `qualite/qual01_mort_thread.py` ; vérification du réglage de Daphne (`daphne/cli.py`).

**Recommandation.** Un `LOGGING` explicite : sortie standard, format horodaté, niveau INFO pour `game`, `agents` et `monitoring`. Journaliser chaque échec de fournisseur (modèle, statut, durée, sans contenu). Garder la règle « jamais de pseudo ni de message » ([RGPD-07](#rgpd-07)).

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-22"></a>

### 🔵 QUAL-22 — Outils de vérification à réparer et à fusionner
**Niveau** : Mineure · **Catégorie** : Qualité (preuves et tests) · **Origine** : les quatre rapports ; reste de QUAL-03

**Constat.**
1. **`qual03_tests_mutation.py` s'interrompt sur M04** : les lignes visées par M04 et M14 ont été réécrites par COUT-03 et FON-03. Une fois adaptée, la campagne tue 15 mutants sur 15 (Hazel, Edilene) ou 14 sur 15 (Alexandre, Flora). L'écart vient de la réécriture de M04 : retirer la condition `is_wolf` fait survivre le mutant, car aucun test ne vérifie qu'un non-loup ne reçoit pas le salon pendant la phase des loups. C'est sans effet aujourd'hui, puisque seuls les loups sont appelés dans cette phase, mais le filet de sécurité a disparu.
2. **Le script lui-même** ne vérifie pas que la suite passe *sans* mutant : avec la CI rouge, chaque mutant compterait comme « tué ». Il copie aussi le `.env` et laisse sa copie dans `/tmp` s'il plante.
3. **Correctif non fusionné** : les ancres corrigées par Edilene (`01a09be`) ne sont pas dans `dev`.
4. **Preuves obsolètes** :
   - `sec11_pseudo_antislash.py` affiche « accepté à l'accueil : True » d'après l'ancienne règle ;
   - `sec04_pseudos_reserves.py` affiche un faux « FAILLE CONFIRMÉE », car il juge un prompt construit à la main.
5. **Travail de P1 non fusionné** : preuves SEC-10, SEC-11 et FON-11 hors de `run_all.sh` ; 5 fichiers de tests non fusionnés.
6. **Mesures faussées** : celles de COUT-01 et COUT-03 dans `01_audit_initial/suivi_correctifs/SUIVI_CORRECTIFS_P2.md` (section 5).

**Recommandation.**
- Fusionner `01a09be` et les tests de P1.
- Ajouter le test qui tue M04 réécrit (un villageois ne reçoit jamais le salon, quelle que soit la phase).
- Contrôler la suite sans mutant, exclure `.env`, nettoyer avec `try/finally`.
- Corriger les deux preuves obsolètes.
- Ajouter toutes les preuves à `run_all.sh`.
- Corriger les mesures du suivi P2.

**Estimation** : 1 h 30.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-25"></a>

### 🔵 QUAL-25 — `/healthz/` ne détecte pas un thread de jeu bloqué
**Niveau** : Mineure · **Catégorie** : Exploitation · **Origine** : Hazel ; reste de QUAL-11

**Constat.** `/healthz/` vérifie que le thread de jeu **existe**, pas qu'il **avance**. `docs/exploitation.md` promet un 503 qui n'arrive jamais dans ce cas.

**Preuve.** `qualite/qual11_thread_bloque.py` → thread bloqué : `200 {"partie_en_cours": true, "problemes": []}`.

**Recommandation.** Horodater la dernière progression de la partie. Répondre 503 si elle est trop ancienne alors qu'une partie tourne, en tenant compte des délais humains. Corriger la documentation.

**Estimation** : 1 h.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-26"></a>

### 🔵 QUAL-26 — Fils de discussion probablement relus en entier par les lecteurs d'écran
**Niveau** : Mineure (à vérifier) · **Catégorie** : Accessibilité · **Origine** : Edilene ; noté en limite par Flora

**Constat.** Les salons du village et des loups sont des zones `aria-live="polite"`. À chaque nouveau message, `renderLog` les vide et les reconstruit entièrement (`replaceChildren`). Avec la plupart des lecteurs d'écran, tout le fil serait relu à chaque message. Ce constat vient de la lecture du code.

**Recommandation.** N'ajouter que les nouveaux messages, puis vérifier avec NVDA ou VoiceOver.

**Estimation** : 1 h 30.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-20"></a>

### ⚪ SEC-20 — Veille des dépendances et de la CI incomplète
**Niveau** : Pas urgente · **Catégorie** : Sécurité (veille) · **Origine** : Hazel, Edilene et Alexandre

**Constat.**
- `pip-audit` ne tourne qu'au push, sans exécution planifiée : une vulnérabilité publiée pendant une période sans commit passe inaperçue.
- Les outils de développement (`pytest`, `ruff`, `pip-audit`) n'ont pas de version figée en CI.
- `actions/checkout@v4`, `actions/setup-python@v5` et `gitleaks-action@v2` sont signalés en fin de vie (Node.js 20).
- Aucune vérification de types (`mypy`), pourtant évoquée par QUAL-04.

**Recommandation.** Exécution planifiée hebdomadaire, versions figées des outils, mise à jour des actions (Dependabot les proposera).

**Estimation** : 40 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="cout-07"></a>

### ⚪ COUT-07 — Le budget de jetons ignore les réponses sans champ `usage`
**Niveau** : Pas urgente · **Catégorie** : Coûts · **Origine** : Hazel ; réserve sur COUT-01

**Constat.** Une réponse sans champ `usage`, ou avec un `usage` non entier, ne compte rien dans le budget. L'impact est limité par le plafond de tours : 37 appels au pire.

**Preuve.** `ia_couts/pire_partie.py sans_usage 20 20000`.

**Recommandation.** Compter une estimation (taille du prompt et de la réponse) quand `usage` manque, et le journaliser.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-12"></a>

### ⚪ FON-12 — Formulations de prompts à corriger
**Niveau** : Pas urgente · **Catégorie** : Fonctionnel (prompts) · **Origine** : suivi P2, confirmé par Hazel (10 combinaisons sur 10), Alexandre et Flora ; reste de QUAL-13

**Constat.**
- Les fragments de personnalité sont au masculin (« charmant, chaleureux », « stratège froid », « Anxieux ») et sont envoyés aussi à Ines et Sarah.
- L'avertissement de jour d'un loup parle de « ton allié loup » même quand l'allié est mort (`agents/provider.py:281`).

**Recommandation.** Formulations épicènes, ou variante féminine par fragment ; avertissement conditionnel. Ajouter un test par prénom féminin et par loup isolé.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-15"></a>

### ⚪ FON-15 — Libellés de phase incohérents
**Niveau** : Pas urgente · **Catégorie** : Fonctionnel (interface) · **Origine** : Hazel et Flora

**Constat.**
- À deux joueurs, le raccourci de FON-10 sort avant de changer de phase : l'écran affiche « Nuit — la sorcière » pendant le jour sans vote (`engine/engine.py`).
- « Jour — vote · tour N+1 » s'affiche pendant « La nuit tombe ».
- « Tour » désigne à la fois la manche et le tour de parole.
- Le titre de fin dit « Le Village gagnent ! » (`play.js`).

**Preuves.** `rgpd_interface/fon10.py` ; reproduction directe de `run_day_cycle` à deux joueurs.

**Recommandation.** Changer de phase avant les annonces, distinguer « manche » et « tour de parole », accorder le titre de fin.

**Estimation** : 25 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-20"></a>

### ⚪ FON-20 — Robustesse des réponses des IA
**Niveau** : Pas urgente · **Catégorie** : Fonctionnel (robustesse) · **Origine** : Hazel ; réserve sur FON-05 et COUT-02

**Constat.**
- Un objet JSON **cité** dans le texte d'une réponse non conforme est pris pour la réponse (`agents/schema.py`).
- Un message coupé à 500 caractères peut en faire 660 une fois les identifiants remplacés par les pseudos.

**Preuve.** `ia_couts/divers.py`.

**Recommandation.** Ne retenir un objet extrait que s'il n'est pas entouré de guillemets, ou retenir le dernier objet valide. Tronquer après le remplacement des identifiants.

**Estimation** : 40 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-23"></a>

### ⚪ QUAL-23 — Documentation en retard sur le code
**Niveau** : Pas urgente · **Catégorie** : Qualité (documentation) · **Origine** : Hazel, Alexandre et Flora ; réserve sur QUAL-06

**Constat.**
- **README** :
  - il annonce 259 tests (896, ou 985 avec ceux de P1) ;
  - il place l'admin de production sur `/admin/` ;
  - il décrit une victoire « quand un camp est éliminé », contraire à la règle validée ;
  - il omet les variables obligatoires des mentions légales et `MINIMUM_AGE`.
- **`docs/exploitation.md`** affirme qu'un mot de passe faible fait échouer le build, ce qui est faux pour un compte existant ([SEC-17](#sec-17)).
- **`01_audit_initial/REPARTITION_TACHES.md`**, ligne 5 : il annonce des constats ajoutés au rapport, qui en ont été retirés.
- **`config/settings.py`** : le commentaire de `FAKE_AI` est séparé de son réglage.

**Recommandation.** Mettre ces documents à jour.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-24"></a>

### ⚪ QUAL-24 — Pages 400 et 403 par défaut, bandeau hors des zones repères
**Niveau** : Pas urgente · **Catégorie** : Interface · Accessibilité · **Origine** : Hazel ; réserve sur QUAL-17

**Constat.** Les pages 400 et 403 (dont l'échec CSRF) restent celles de Django : leur style en ligne est bloqué par la CSP, et elles n'ont pas de favicon. Sur `/jouer/`, axe-core signale le bandeau IA hors des zones repères (« region »).

**Recommandation.** Gabarits `400.html` et `403_csrf.html` du jeu. Placer le bandeau dans une zone repère.

**Estimation** : 20 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-27"></a>

### ⚪ QUAL-27 — Réglages fragiles ou non configurables
**Niveau** : Pas urgente · **Catégorie** : Robustesse (configuration) · **Origine** : Edilene, Hazel et Flora

**Constat.**
- `HUMAN_TIMEOUT_S`, `DEBATE_DURATION_S`, `IDLE_ABANDON_S` et `PHASE_PAUSE_S` sont convertis directement par `int()` ou `float()` : `HUMAN_TIMEOUT_S=75s` empêche le démarrage (`ValueError`). La lecture tolérante `env_int` existe déjà pour `AI_TOKEN_BUDGET`.
- `MAX_GAME_DURATION_S`, `MAX_HUMAN_TIMEOUTS`, `GAME_RETENTION_S` et `MAX_GAMES_PER_IP_PER_HOUR` sont présentés comme « réglables », mais ne sont lus dans aucune variable d'environnement.

**Recommandation.** Utiliser `env_int`, et une version décimale, pour toutes ces variables. Les documenter dans `.env.example`.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-29"></a>

### ⚪ QUAL-29 — Petites incohérences de code
**Niveau** : Pas urgente · **Catégorie** : Qualité · **Origine** : Hazel et Edilene ; réserve sur QUAL-05

**Constat.**
- `_report_usage` et `_report_call` (`agents/client.py`) avalent toute exception sans trace (`except Exception: pass`).
- `logger` est déclaré deux fois dans `agents/provider.py`.
- L'identifiant de partie peut être faux dans le journal d'erreur de la boucle de jeu (`game/session.py`, lu après un changement de partie).
- Course minime sur les compteurs d'IA entre deux parties (`revue/stats_race.py`).

**Recommandation.** Avertissement dans les journaux au lieu de `pass` ; une seule déclaration ; identifiant capturé au lancement du thread ; mise à jour des compteurs sous le même verrou que le changement de partie.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)
