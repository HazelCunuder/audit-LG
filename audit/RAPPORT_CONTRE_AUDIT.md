# Rapport de contre-audit — Loup-Garou solo contre des agents IA

| | |
|---|---|
| **Client** | Studio Lanterne |
| **Dépôt audité** | `HazelCunuder/audit-LG` — branche `feat/lastAudit_Flora`, commit `3178845` (10 déc. 2026), qui réunit les correctifs des blocs P1 à P4. Le travail de P1 encore non fusionné (`origin/feat/correction-alex`, commit `4a4a6c4`) a aussi été rejoué. |
| **Référence** | [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) (audit du 8 déc. 2026, commit `ac2e6ad`, 51 constats), [`SUIVI_CORRECTIFS_P1.md`](SUIVI_CORRECTIFS_P1.md), [`SUIVI_CORRECTIFS_P2.md`](SUIVI_CORRECTIFS_P2.md) |
| **Auteure** | Flora Delacroix, avec les constats d'Alexandre Crestien (bloc P1) |
| **Date** | 10 décembre 2026 (fin du jour 3) |
| **Périmètre** | Vérification des 51 constats du premier audit ; nouvel audit complet du code corrigé (sécurité, RGPD, AI Act, fonctionnel, qualité, coûts, intégration continue) ; constats ajoutés pendant les jours 2 et 3 |
| **Preuves** | `audit/preuves/` ; commandes de reproduction citées dans chaque fiche (section 8) |

---

## 1. Résumé du contre-audit

**Peut-on mettre le jeu en ligne en l'état ? Pas encore.** Le code a beaucoup progressé, mais quatre points bloquent encore une mise en ligne sereine.

**Ce qui a été corrigé.** 44 des 51 constats du premier audit sont corrigés et vérifiés, dont les 3 critiques, 5 des 6 hautes et 8 des 10 majeures ; 3 autres le sont en partie. Toutes les preuves du premier audit affichent `[non reproduit]`. La suite de tests est passée de 259 à 896 tests (97 % de couverture). `check --deploy` ne signale plus rien, aucune dépendance n'a de vulnérabilité connue, et le coût d'une partie est divisé par 7,7 (≈ 300 000 → 39 000 jetons d'entrée).

**Ce qui bloque encore :**

1. **Le site en ligne tourne toujours sur la version auditée** ([SEC-13](#sec-13), critique). Les correctifs sont dans le dépôt de l'équipe d'audit, pas en production. Le 10 décembre, `https://loups-garous-wtmj.onrender.com` n'a ni CSP, ni cookie `Secure`, ni `/healthz/` : les trois failles critiques du premier audit y restent exploitables.
2. **La limite de parties par IP bloquerait le jeu pour tout le monde** ([SEC-10](#sec-10), critique). Elle a été ajoutée pour corriger SEC-02. Derrière le proxy de Render et Cloudflare, tous les visiteurs ont la même adresse : trois parties lancées par n'importe qui ferment le site pendant une heure.
3. **L'intégration continue est rouge** ([QUAL-20](#qual-20), haute). Trois tests passent en local et échouent en CI, parce qu'ils dépendent du fichier `.env` du développeur. Tant qu'elle est rouge, aucune pull request n'est vérifiée.
4. **Le quota gratuit d'IA ne permet qu'une quinzaine de parties par jour pour tout le site** ([COUT-06](#cout-06), haute). Au-delà, toutes les parties se jouent avec des IA muettes et des votes tirés au sort, et rien ne prévient les joueurs.

S'y ajoutent 2 constats majeurs : la durée de la phase de la sorcière révèle ses potions ([FON-11](#fon-11)), et l'adresse IP est gardée au-delà de l'heure annoncée ([RGPD-06](#rgpd-06)). Viennent ensuite 15 constats mineurs ou pas urgents.

**Erreurs de l'équipe d'audit, corrigées dans ce rapport :**
- Les mesures « par partie » de COUT-01 et COUT-03 publiées dans `SUIVI_CORRECTIFS_P2.md` ont été faites avec un script de mesure cassé ([QUAL-22](#qual-22)). Les chiffres justes sont en section 5.
- Le premier audit recommandait de retirer `django.contrib.messages` (QUAL-14). C'est impossible : l'admin Django en a besoin.
- Deux constats différents portaient l'identifiant FON-11. Celui du bloc P2 devient [FON-14](#fon-14).

### Échelle de gravité (5 niveaux, inchangée)

| Niveau | Définition | Quand corriger |
|---|---|---|
| 🔴 **Critique** | Exploitable aujourd'hui sans compétence particulière ; atteint d'autres joueurs ou la disponibilité du service pour tous | Immédiatement, avant toute mise en ligne |
| 🟠 **Haute** | Risque réel et prouvé (non-conformité légale, fuite d'information de jeu, coût ou blocage du service), sans condition particulière | Avant la publication |
| 🟣 **Majeure** | Défaut réel, mais dont l'exploitation demande une condition particulière ou dont l'impact est limité | Avant ou juste après la publication |
| 🔵 **Mineure** | Robustesse, confort de jeu, qualité ou dette technique, à faible impact | À planifier |
| ⚪ **Pas urgente** | Amélioration ou hygiène sans impact actuel | Quand le temps le permet |

### Chiffres clés

**Bilan des 51 constats du premier audit** (détail en section 3)

| État | Nombre |
|---|---|
| ✅ Corrigé et vérifié | 44 |
| ⚠️ Corrigé en partie (un constat de suivi est ouvert) | 3 (RGPD-01, QUAL-01, QUAL-03) |
| ❔ Corrigé selon les commits, preuve non rejouée (navigateur) | 2 (QUAL-08, QUAL-12) |
| ❌ Ouvert, en attente d'une décision du studio | 2 (QUAL-02, QUAL-16) |

**Constats de ce contre-audit**

| Niveau | Nombre | Effort estimé |
|---|---|---|
| 🔴 Critique | 2 | 1 h 30 (+ mesure en production et décision de déploiement) |
| 🟠 Haute | 2 | 2 h 30 (+ décision de budget) |
| 🟣 Majeure | 2 | 1 h 30 (+ décision de jeu) |
| 🔵 Mineure | 11 | 7 h 05 |
| ⚪ Pas urgente | 4 | 1 h 25 |
| **Total** | **21** | **≈ 14 h** |

Les 21 constats se répartissent ainsi : 6 relevés par P1 (SEC-10, SEC-11, FON-11, RGPD-06, SEC-12, FON-13), 3 ajoutés par P2 pendant les corrections (COUT-06, FON-12, FON-14) et 12 nouveaux.

<a id="synthese"></a>

### Tableau de synthèse

Cliquer sur un identifiant ouvre la fiche détaillée (section 8).

| ID | Niveau | Catégorie | Constat | Recommandation | Estimation |
|---|---|---|---|---|---|
| **[SEC-10](#sec-10)** | 🔴 Critique | Sécurité · Disponibilité | Derrière le proxy de Render et Cloudflare, la limite de 3 parties par IP s'applique à tout le site : un visiteur bloque le jeu pour tous (régression du correctif de SEC-02) | Mesurer en production les en-têtes reçus, puis identifier le client par l'en-tête de la plateforme ou en comptant les proxys depuis la droite de `X-Forwarded-For` ; jamais la première adresse | 1 h + mesure |
| **[SEC-13](#sec-13)** | 🔴 Critique | Sécurité · Déploiement | Le site en ligne tourne toujours sur la version auditée : les 3 failles critiques du premier audit y sont exploitables | Déployer la version corrigée, ou suspendre le site, ou le protéger par mot de passe | 30 min + décision |
| **[QUAL-20](#qual-20)** | 🟠 Haute | Qualité (CI) | CI rouge : 3 tests échouent en CI et passent en local, car ils dépendent du `.env` du développeur | Rendre les tests indépendants de l'environnement ; ne pas charger `.env` pendant les tests | 30 min |
| **[COUT-06](#cout-06)** | 🟠 Haute | Coûts · Disponibilité | Aucun budget global : le quota gratuit permet ≈ 15 parties par jour pour tout le site, puis toutes les parties se jouent avec des IA muettes | Budget quotidien global et message sur l'accueil ; suivre les en-têtes de quota de Groq ; décision sur une offre payante | 2 h + décision |
| **[FON-11](#fon-11)** | 🟣 Majeure | Fonctionnel (fuite d'information) | La durée de la phase « Nuit — la sorcière » révèle ses potions restantes | Durée fixe ou minimale pour chaque phase de nuit | 1 h + décision |
| **[RGPD-06](#rgpd-06)** | 🟣 Majeure | RGPD (conservation) | L'adresse IP, annoncée « 1 heure en mémoire », y reste tant que le visiteur ne revient pas | Effacer chaque adresse au bout d'une heure, même sans nouvelle visite | 30 min |
| **[SEC-11](#sec-11)** | 🔵 Mineure | Sécurité (validation) | Le pseudo sert de modèle de remplacement dans `re.sub` : un `\` rend les IA muettes. L'accueil refuse ces pseudos depuis SEC-04, mais le défaut reste dans le code | Remplacement littéral (`lambda m: pseudo`) | 15 min |
| **[SEC-12](#sec-12)** | 🔵 Mineure | Disponibilité | 3 parties par heure et par IP, c'est peu pour une famille ou une classe derrière la même box | Faire fixer la limite par le studio, en tenant compte de COUT-06 | 15 min + décision |
| **[FON-13](#fon-13)** | 🔵 Mineure | Fonctionnel (interface) | Une partie coupée automatiquement renvoie le joueur à l'accueil sans explication | Transmettre la raison et l'afficher sur l'accueil | 45 min |
| **[FON-14](#fon-14)** | 🔵 Mineure | Fonctionnel (prompts) | Les IA savent qui est l'humain (identifiant `human`, prompt « un joueur humain ») et le désignent en jeu | Consigne, et identifiants neutres et mélangés dans les prompts | 1 h |
| **[COUT-07](#cout-07)** | 🔵 Mineure | Coûts · Configuration | Une clé OpenRouter sans `OPENROUTER_MODELS` rend OpenRouter inutilisable sans le dire ; `game.E002` affiche alors « clés vides » | Modèles OpenRouter par défaut ; message de contrôle précis | 20 min |
| **[QUAL-21](#qual-21)** | 🔵 Mineure | Qualité (exploitation) | Aucune configuration `LOGGING` : les journaux d'information sont perdus, les autres sortent sans date ni niveau | Configurer `LOGGING` (format, niveau INFO pour les applications du projet) | 30 min |
| **[RGPD-07](#rgpd-07)** | 🔵 Mineure | RGPD (journaux) | Un journal ajouté par FON-03 peut contenir le pseudo du joueur, contrairement à ce qu'annonce la page de confidentialité | Journaliser l'identifiant retenu, jamais le texte de la cible | 10 min |
| **[FON-16](#fon-16)** | 🔵 Mineure | Fonctionnel · AI Act | Coupe-circuit activé : les IA sont remplacées par l'IA scriptée sans que le joueur le sache ; le badge affiche encore le dernier modèle | Bandeau dédié ; badge « IA scriptée » | 30 min |
| **[SEC-14](#sec-14)** | 🔵 Mineure | Sécurité · Conformité (modération) | Le filtre laisse passer les insultes sexistes, l'incitation au suicide et les contournements simples (`s4le`) | Élargir la liste ; évaluer un modèle de modération (Llama Guard chez Groq) | 1 h 30 |
| **[FON-17](#fon-17)** | 🔵 Mineure | Fonctionnel (interface) | L'apostrophe typographique `’` (claviers mobiles) et `Œ` font refuser le pseudo, avec un message qui dit les apostrophes autorisées | Normaliser `’` en `'` ; élargir la liste blanche aux lettres latines étendues | 20 min |
| **[QUAL-22](#qual-22)** | 🔵 Mineure | Qualité (preuves et tests) | Outils de vérification à jour en partie seulement : script de mutation cassé, mutant survivant, preuve SEC-11 obsolète, mesures de coût fausses, travail de P1 non fusionné | Fusionner `feat/correction-alex` ; mettre à jour les mutants et les preuves ; corriger les mesures du suivi P2 | 1 h 30 |
| **[FON-12](#fon-12)** | ⚪ Pas urgente | Fonctionnel (prompts) | Personnalités rédigées au masculin, envoyées aussi aux IA féminines | Rédaction épicène ou variante féminine | 30 min |
| **[RGPD-08](#rgpd-08)** | ⚪ Pas urgente | RGPD (transparence) | Le stockage de session du navigateur (bandeau refermé) n'est pas mentionné sur la page de confidentialité | Une ligne dans la section cookies | 10 min |
| **[FON-15](#fon-15)** | ⚪ Pas urgente | Fonctionnel (interface) | À deux joueurs, l'écran affiche « Nuit — la sorcière » pendant le jour sans vote | Passer en phase de jour avant l'annonce | 15 min |
| **[QUAL-23](#qual-23)** | ⚪ Pas urgente | Qualité (documentation) | Documentation en décalage avec le code (nombre de tests, adresse de l'admin, réglages présentés comme configurables, promesse des règles d'usage) | Mettre à jour README, `.env.example`, réglages et mentions légales | 30 min |

**Constats du premier audit restés ouverts** (décision du studio) : [QUAL-02](RAPPORT_AUDIT.md#qual-02) (une seule partie pour tout le serveur, hors reprise) et [QUAL-16](RAPPORT_AUDIT.md#qual-16) (pas de licence).

---

## 2. Méthode

1. **Relecture intégrale du code modifié** depuis le commit audité : 54 fichiers d'application (+3 400 / −344 lignes), configuration de déploiement, CI, gabarits, JavaScript et documentation. Les nouvelles briques ont été relues en premier : session et limite par IP, coupe-circuit, CSP, contrôles système, journaux.
2. **Reproduction de la CI** à l'identique, dans un export propre du commit (`git archive`), sans `.env`, sans CSS compilé et sans base locale : `ruff check .`, `makemigrations --check`, `pytest`, `pip-audit --require-hashes`, puis vérification que `requirements.lock` est à jour.
3. **Toutes les preuves du premier audit relancées** (`run_all.sh`, `qual03_tests_mutation.py`), ainsi que les trois preuves et les cinq fichiers de tests de P1 restés sur `feat/correction-alex`.
4. **Vérifications ciblées** par de petits scripts qui pilotent le vrai code : horloge simulée (conservation des IP), réglages de production simulés (`check --deploy`), mutants écrits à la main, pseudos piégés, filtre de modération, rendu des pages d'admin sous CSP, niveaux de journal.
5. **Site en ligne** : deux requêtes de lecture seulement (`/` et `/healthz/`), sans aucune tentative d'attaque.
6. **Sources externes**, consultées le 10 décembre 2026 : documentation des quotas de Groq, retours de la communauté Render sur `X-Forwarded-For`. Ces sources ne valent pas une mesure : les fiches indiquent quand une vérification en production reste nécessaire.
7. **Gravité et estimation** : mêmes règles que le premier audit. L'effort comprend la correction et son test de non-régression.
8. **Aucun appel réel aux LLM** dans ce contre-audit, pour économiser les crédits partagés. Les appels réels des jours 2 et 3 sont rappelés en section 3.

### Résultats des contrôles automatiques

| Contrôle | Premier audit (8 déc.) | Contre-audit (10 déc.) |
|---|---|---|
| `pytest`, poste local | ✅ 259 tests (en deux lanceurs) | ✅ 896 tests, un seul lanceur |
| `pytest`, conditions de la CI (sans `.env`) | — | ❌ **3 échecs** ([QUAL-20](#qual-20)) |
| Tests de P1 non fusionnés | — | 89 réussis, **14 échecs attendus** : SEC-10, SEC-11 et FON-11 ne sont pas corrigés |
| Couverture (lignes / branches) | 98 % / 97 % | ✅ 97 % (branches comprises) |
| `ruff check .` | ⚠️ 12 remarques | ✅ Aucune remarque (configuration du projet) |
| `makemigrations --check` | — | ✅ Aucune migration manquante |
| `check --deploy`, réglages de production | ⚠️ 4 avertissements | ✅ 0 (2 avertissements volontairement désactivés et justifiés : `axes.W006`, `security.W021`) |
| `pip-audit --require-hashes -r requirements.lock` | ✅ 0 vulnérabilité | ✅ 0 vulnérabilité ; fichier de versions à jour |
| `bandit` | ✅ | ✅ 10 remarques de faible gravité (`random` hors cryptographie, `try/except/pass` documentés) |
| Secrets dans l'historique (206 commits) | ✅ | ✅ Aucune clé ni mot de passe (seulement des valeurs de test) |
| CSP sur l'admin Django | — | ✅ Aucun script ni style en ligne sur 4 pages d'admin : l'admin fonctionne sous la CSP stricte |
| Tests de mutation (`qual03_tests_mutation.py`) | ⚠️ 3 mutants survivants sur 14 | ⚠️ Script interrompu ; 13 tués sur 13 applicables, 2 obsolètes, 1 équivalent survivant ([QUAL-22](#qual-22)) |
| Site en ligne | En-têtes par défaut | ❌ Toujours la version auditée ([SEC-13](#sec-13)) |

---

## 3. Suivi des 51 constats du premier audit

« Vérification » indique ce qui a été rejoué le 10 décembre. Une preuve « rejouée » affiche `[non reproduit]`, ou une mesure conforme à l'objectif.

| ID | Niveau initial | État | Vérification | Reste à faire |
|---|---|---|---|---|
| [SEC-01](RAPPORT_AUDIT.md#sec-01) | 🔴 | ✅ | `sec01_fuite_websocket.py` rejouée | — |
| [SEC-02](RAPPORT_AUDIT.md#sec-02) | 🔴 | ✅ | `sec02_*` rejouée ; abandon après 30 s sans client, durée maximale, inactivité | La limite par IP a introduit [SEC-10](#sec-10) |
| [COUT-01](RAPPORT_AUDIT.md#cout-01) | 🔴 | ✅ | `cout01_*` : 301 → 10 appels | Budget global : [COUT-06](#cout-06) |
| [COUT-02](RAPPORT_AUDIT.md#cout-02) | 🟠 | ✅ | Messages ≤ 500 caractères (496 mesurés), `max_tokens` à 400 | — |
| [PERF-01](RAPPORT_AUDIT.md#perf-01) | 🟠 | ✅ | `perf01_*` : 240 s → 20 s par tour, 40 s par vote | — |
| [RGPD-01](RAPPORT_AUDIT.md#rgpd-01) | 🟠 | ⚠️ | Page relue : les 4 points sont corrigés | Conservation de l'IP : [RGPD-06](#rgpd-06) ; journaux : [RGPD-07](#rgpd-07) |
| [RGPD-02](RAPPORT_AUDIT.md#rgpd-02) | 🟠 | ✅ | `/mentions-legales/` ; contrôle `game.E001` au build | — |
| [RGPD-03](RAPPORT_AUDIT.md#rgpd-03) | 🟠 | ✅ | Routeurs refusés, `data_collection: deny`, fournisseurs et clauses types nommés ; décision du studio du 9 déc. | — |
| [FON-01](RAPPORT_AUDIT.md#fon-01) | 🟠 | ✅ | `fon01_*` rejouée ; mutant M13 tué | Même information par la durée de phase : [FON-11](#fon-11) |
| [SEC-03](RAPPORT_AUDIT.md#sec-03) | 🟣 | ✅ | `sec03_*` rejouée | — |
| [SEC-04](RAPPORT_AUDIT.md#sec-04) | 🟣 | ✅ | `sec04_*` rejouée | Effet de bord : [FON-17](#fon-17) |
| [SEC-05](RAPPORT_AUDIT.md#sec-05) | 🟣 | ✅ | `sec05_*` rejouée ; mot de passe d'au moins 12 caractères, django-axes | — |
| [SEC-06](RAPPORT_AUDIT.md#sec-06) | 🟣 | ✅ | `check --deploy` : 0 ; CSP stricte, compatible avec l'admin | Pas encore en production : [SEC-13](#sec-13) |
| [SEC-07](RAPPORT_AUDIT.md#sec-07) | 🟣 | ✅ | Filtre sur l'entrée et la sortie, règles d'usage publiées | Trous du filtre : [SEC-14](#sec-14) |
| [FON-02](RAPPORT_AUDIT.md#fon-02) | 🟣 | ✅ | `agents_sorties_*` rejouée | — |
| [RGPD-04](RAPPORT_AUDIT.md#rgpd-04) | 🟣 | ✅ | `rgpd04_*` rejouée ; effacement 10 min après la fin | — |
| [COUT-03](RAPPORT_AUDIT.md#cout-03) | 🟣 | ✅ | Manche 3 : 7 050 → 2 092 jetons par appel | Gain réel dû au prompt condensé ; la fenêtre d'historique n'agit que sur les parties longues (section 5) |
| [QUAL-01](RAPPORT_AUDIT.md#qual-01) | 🟣 | ⚠️ | Échecs journalisés, partie interrompue annoncée, alerte « IA injoignable » | `LOGGING` jamais configuré : [QUAL-21](#qual-21) |
| [QUAL-02](RAPPORT_AUDIT.md#qual-02) | 🟣 | ❌ | — | Hors reprise, décision du studio |
| [SEC-08](RAPPORT_AUDIT.md#sec-08) | 🔵 | ✅ | `sec08_*` rejouée : erreur propre, origine étrangère refusée | — |
| [SEC-09](RAPPORT_AUDIT.md#sec-09) | 🔵 | ✅ | `requirements.lock` avec empreintes, `pip-audit` et Dependabot | — |
| [RGPD-05](RAPPORT_AUDIT.md#rgpd-05) | 🔵 | ✅ | 15 ans, affiché (décision du 9 déc.) | — |
| [IA-01](RAPPORT_AUDIT.md#ia-01) | 🔵 | ✅ | « (vote par défaut) » dans l'annonce | — |
| [IA-02](RAPPORT_AUDIT.md#ia-02) | 🔵 | ✅ | Badge 🤖 dans `play.js` | — |
| [FON-03](RAPPORT_AUDIT.md#fon-03) | 🔵 | ✅ | 2 appels par votant, raison du refus transmise | Journal : [RGPD-07](#rgpd-07) |
| [FON-04](RAPPORT_AUDIT.md#fon-04) | 🔵 | ✅ | `fon04_debat_deborde.py` : +0 s | — |
| [FON-05](RAPPORT_AUDIT.md#fon-05) | 🔵 | ✅ | Bloc ```` ```json ````, `<think>` et phrase d'introduction acceptés | — |
| [FON-06](RAPPORT_AUDIT.md#fon-06) | 🔵 | ✅ | 300 parties : chaque prénom a les 5 personnalités | — |
| [FON-07](RAPPORT_AUDIT.md#fon-07) | 🔵 | ✅ | Rotation du premier orateur (`speaking_order`) | — |
| [FON-08](RAPPORT_AUDIT.md#fon-08) | 🔵 | ✅ | `my_night_actions` dans le contexte | — |
| [FON-09](RAPPORT_AUDIT.md#fon-09) | 🔵 | ✅ | `fon09_*` : 0 combinaison contradictoire sur 15 | — |
| [FON-10](RAPPORT_AUDIT.md#fon-10) | 🔵 | ✅ | Supériorité stricte validée le 9 déc., affichée sur l'accueil | Affichage à deux joueurs : [FON-15](#fon-15) |
| [COUT-04](RAPPORT_AUDIT.md#cout-04) | 🔵 | ✅ | Coupe-circuit dans l'admin, relu toutes les 5 s | Joueur non prévenu : [FON-16](#fon-16) |
| [COUT-05](RAPPORT_AUDIT.md#cout-05) | 🔵 | ✅ | 0 requête sans clé ; `game.E002` au build | [COUT-07](#cout-07), [QUAL-20](#qual-20) |
| [QUAL-03](RAPPORT_AUDIT.md#qual-03) | 🔵 | ⚠️ | Lanceur unique ; 896 tests | Outils de vérification : [QUAL-22](#qual-22) |
| [QUAL-04](RAPPORT_AUDIT.md#qual-04) | 🔵 | ✅ | CI : tests, `ruff`, migrations, `pip-audit`, fichier de versions, `gitleaks` | CI rouge : [QUAL-20](#qual-20) |
| [QUAL-05](RAPPORT_AUDIT.md#qual-05) | 🔵 | ✅ | Une seule boucle de partie (`GameEngine.play`), clauses `except` corrigées | — |
| [QUAL-06](RAPPORT_AUDIT.md#qual-06) | 🔵 | ✅ | README, `.env.example`, `.gitignore` complétés | Décalages restants : [QUAL-23](#qual-23) |
| [QUAL-07](RAPPORT_AUDIT.md#qual-07) | 🔵 | ✅ | Contraste 5,09:1 | — |
| [QUAL-08](RAPPORT_AUDIT.md#qual-08) | 🔵 | ❔ | Commit `8edd789` relu | Rejouer `qual08_selecteur_role.py` (navigateur) |
| [QUAL-09](RAPPORT_AUDIT.md#qual-09) | 🔵 | ✅ | `manage.py export_couts`, procédure dans `docs/exploitation.md` | — |
| [QUAL-10](RAPPORT_AUDIT.md#qual-10) | ⚪ | ✅ | Démarrage à froid documenté et annoncé sur l'accueil | — |
| [QUAL-11](RAPPORT_AUDIT.md#qual-11) | ⚪ | ✅ | `/healthz/` vérifie le moteur et le thread de jeu | — |
| [QUAL-12](RAPPORT_AUDIT.md#qual-12) | ⚪ | ❔ | Commit `47bb680` relu (`grid-cols-1` sur mobile) | Vérifier au navigateur |
| [QUAL-13](RAPPORT_AUDIT.md#qual-13) | ⚪ | ✅ | Formulations conditionnelles et en français | — |
| [QUAL-14](RAPPORT_AUDIT.md#qual-14) | ⚪ | ✅ | `report()` supprimé ; `messages` **conservé** : il est requis par l'admin (le constat d'origine était erroné) | — |
| [QUAL-15](RAPPORT_AUDIT.md#qual-15) | ⚪ | ✅ | Source unique `GENRES` dans `engine/roster.py` | Genre des personnalités : [FON-12](#fon-12) |
| [QUAL-16](RAPPORT_AUDIT.md#qual-16) | ⚪ | ❌ | Aucun fichier `LICENSE` | Décision du studio |
| [QUAL-17](RAPPORT_AUDIT.md#qual-17) | ⚪ | ✅ | Gabarits 404 et 500, favicon | — |
| [QUAL-18](RAPPORT_AUDIT.md#qual-18) | ⚪ | ✅ | `qual18_diffusion_sondage.py` : diffusion sur événement | — |
| [QUAL-19](RAPPORT_AUDIT.md#qual-19) | ⚪ | ✅ | Consigne « Parle uniquement en ton nom » | — |

**Appels réels aux LLM pendant les corrections** (rappel, aucun nouveau dans ce contre-audit)

| Correctif | Appels | Résultat |
|---|---|---|
| COUT-02 | 1 par modèle Groq | Réponses sous 400 jetons, raisonnement minimal |
| COUT-03 | 4 | JSON valide, en français, dans le personnage, sans fuite |
| FON-05 | 8 (dont 3 relancés par erreur) | Les 3 modèles Groq acceptent le mode JSON ; OpenRouter refusé (429) et donc non vérifié |

---

## 4. Points forts constatés

- **Les correctifs sont prouvés, pas seulement déclarés.** Chaque constat corrigé a son test de non-régression, et les preuves du premier audit sont rejouables (`run_all.sh`). La suite est passée de 259 à 896 tests, avec 97 % de couverture branches comprises.
- **La chaîne d'outillage demandée existe** : CI (tests, `ruff`, migrations, `pip-audit`, fichier de versions figées et vérifié, `gitleaks`), Dependabot, contrôles système qui font échouer le build de production sans mentions légales ni clé d'IA.
- **Défense en profondeur sur les IA** :
  - réponses bornées ;
  - mode JSON et validation stricte ;
  - filtre anti-fuite des loups ;
  - échéance de 20 s par tour et disjoncteur ;
  - budget de jetons par partie ;
  - coupe-circuit à chaud.
- **Durcissement web cohérent** : CSP stricte, sans aucun script en ligne et compatible avec l'admin ; HTTPS, HSTS et cookies `Secure` hors DEBUG ; clé secrète obligatoire ; admin à une adresse non triviale, avec mots de passe robustes et blocage après 5 échecs.
- **RGPD** :
  - effacement réel de la partie (abandon, fin plus 10 min, inactivité) ;
  - pas d'IP en base, y compris pour django-axes ;
  - mentions légales complètes ;
  - fournisseurs et mécanisme de transfert nommés ;
  - décisions du studio consignées.
- **Robustesse** : boucle de partie unique, thread de jeu surveillé par `/healthz/`, partie interrompue annoncée au joueur, diffusion de l'état sur événement.

---

## 5. Plan de remédiation et mesures

| Lot | Constats | Effort | Vérification |
|---|---|---|---|
| **Avant tout** | [SEC-13](#sec-13) : déployer la version corrigée, ou suspendre le site | 30 min | `curl -I` du site : en-tête `Content-Security-Policy` présent, `/healthz/` à 200 |
| **0 — Bloquants** | [QUAL-20](#qual-20) (CI verte), [SEC-10](#sec-10) (après la mesure des en-têtes), fusion de `feat/correction-alex` ([QUAL-22](#qual-22)) | 2 h | CI verte sur la pull request ; `sec10_*` à `[non reproduit]` ; les échecs attendus de `test_client_ip.py` passent |
| **1 — Hautes et majeures** | [COUT-06](#cout-06), [RGPD-06](#rgpd-06), [FON-11](#fon-11) | 3 h 30 + décisions | Test à horloge simulée pour le budget du jour et la conservation de l'IP ; `fon11_*` à `[non reproduit]` |
| **2 — Mineures, groupées par fichier** | `agents/provider.py` : [SEC-11](#sec-11), [RGPD-07](#rgpd-07), [FON-14](#fon-14) · `game/views.py` : [FON-17](#fon-17), [SEC-12](#sec-12) · `play.js` : [FON-13](#fon-13), [FON-16](#fon-16) · `agents/client.py` et `game/checks.py` : [COUT-07](#cout-07) · `config/settings.py` : [QUAL-21](#qual-21) · `agents/moderation.py` : [SEC-14](#sec-14) | ≈ 6 h | Échecs attendus de `test_hostile_pseudos.py` levés ; nouveaux tests par constat |
| **3 — Pas urgentes** | [FON-12](#fon-12), [FON-15](#fon-15), [RGPD-08](#rgpd-08), [QUAL-23](#qual-23) | ≈ 1 h 30 | Relecture |

### Objectifs chiffrés du premier audit : mesures au 10 décembre

| Indicateur | Avant (8 déc.) | Objectif | Mesuré (10 déc.) | Outil |
|---|---|---|---|---|
| Appels LLM par partie (latence de 3 s) | 79 | ≤ 40 | ✅ 24 | `cout_mesure_partie.py 40 3` |
| Jetons d'entrée par partie | ≈ 300 000 | ≤ 100 000 | ✅ 39 216 | idem |
| Jetons par appel, manche 3 | 7 050 | ≤ 2 500 | ✅ 2 092 | idem |
| Appels pour un débat de 180 s, humain mort | 301 | ≤ 10 | ✅ 10 | `cout01_debat_sans_plafond.py` |
| Pire durée d'un tour d'IA | 240 s | ≤ 20 s | ✅ 20 s | `perf01_latence_pire_cas.py` |
| Pire durée d'une phase de vote | 2 400 s | ≤ 120 s | ✅ 40 s | idem |
| Bugs volontaires non détectés | 3 sur 14 | 0 | ⚠️ 0 sur 13 applicables ; 2 mutants à réécrire, 1 équivalent survivant | `qual03_tests_mutation.py` ([QUAL-22](#qual-22)) |
| Avertissements `check --deploy` | 4 | 0 | ✅ 0 | `manage.py check --deploy` |
| Failles reproduites par les preuves | toutes | 0 | ✅ 0 sur celles du premier audit ; ❌ 3 sur les preuves de P1 (SEC-10, SEC-11, FON-11) | `run_all.sh` et preuves de P1 |

**Effet réel de COUT-03.** Sur 40 parties simulées, désactiver la fenêtre d'historique ne change presque rien : 39 266 jetons d'entrée par partie au lieu de 39 216. Depuis COUT-01, une partie ne dure plus que 2 ou 3 manches. La fenêtre ne protège donc que les parties longues, comme au jour 8 de `cout03_taille_prompt.py` (3 980 → 1 498 jetons). Le gain réel de COUT-03 vient du prompt système condensé (1 105 → 894 jetons en moyenne).

---

## 6. Limites du contre-audit et questions pour le studio

**Limites**
- **SEC-10** : le comportement du proxy de Render, et de Cloudflare devant lui, n'est pas documenté officiellement. Les retours de la communauté se contredisent : certains disent que l'adresse réelle est à la fin de `X-Forwarded-For`, d'autres qu'elle est en avant-dernière position. Une mesure en production est indispensable avant de corriger.
- **Quotas des fournisseurs** : lus dans la documentation de Groq le 10 décembre. Un blog annonce une baisse à 100 requêtes par jour et par modèle au 14 décembre 2026 ; ce n'est pas confirmé par Groq. Les en-têtes `x-ratelimit-*` des réponses réelles font foi.
- **Interface** : les preuves au navigateur (QUAL-08, QUAL-12) n'ont pas été rejouées. Ni l'accessibilité au lecteur d'écran (les journaux du chat sont reconstruits à chaque mise à jour dans une zone `aria-live`), ni Firefox et Safari n'ont été évalués.
- **Production** : aucun test d'attaque. On ne sait pas non plus si une WebSocket ouverte empêche la mise en veille de l'offre gratuite de Render, comme l'affirme `docs/exploitation.md`.
- **Comportement des IA** : aucun nouvel appel réel. L'effet des consignes modifiées (FON-09, QUAL-19) sur la fréquence réelle des écarts n'est pas mesuré.

**Questions pour le studio**
1. Déployer la version corrigée maintenant, ou suspendre le site d'ici là ([SEC-13](#sec-13)) ?
2. Combien de parties par jour viser ? Le palier gratuit en permet ≈ 15 ; au-delà, il faut un budget ([COUT-06](#cout-06)).
3. Quelle limite de parties par visiteur et par heure ([SEC-12](#sec-12)) ?
4. Accepter des nuits de durée fixe, donc un peu plus longues ([FON-11](#fon-11)) ?
5. Faut-il une vraie modération, qui demanderait un appel de plus par message ([SEC-14](#sec-14)) ?
6. Restent ouvertes depuis le premier audit : multi-parties ([QUAL-02](RAPPORT_AUDIT.md#qual-02)) et licence ([QUAL-16](RAPPORT_AUDIT.md#qual-16)).

---

## 7. Index des preuves

Les preuves du premier audit sont décrites dans [`audit/preuves/README.md`](preuves/README.md) ; toutes ont été relancées le 10 décembre. Ce contre-audit s'appuie en plus sur :

| Preuve | Constats | Où |
|---|---|---|
| `sec10_limite_ip_proxy.py` | [SEC-10](#sec-10) | Branche `origin/feat/correction-alex` (à fusionner, [QUAL-22](#qual-22)) |
| `sec11_pseudo_antislash.py` | [SEC-11](#sec-11) | idem |
| `fon11_duree_phase_sorciere.py` | [FON-11](#fon-11) | idem |
| `game/tests/test_client_ip.py`, `tests/agents/test_hostile_pseudos.py`, `game/tests/test_hidden_information.py`, `game/tests/test_concurrency.py`, `tests/engine/test_invariants_many_games.py` | SEC-10, SEC-11, FON-11 ; invariants | idem : 89 réussis, 14 échecs attendus sur le code actuel |
| Export propre et CI rejouée | [QUAL-20](#qual-20) | Commande dans la fiche |
| Horloge simulée sur `StartLimiter` | [RGPD-06](#rgpd-06) | Commande dans la fiche |
| `cout_mesure_partie.py 40 3`, avec et sans fenêtre d'historique | COUT-03, [COUT-06](#cout-06), [QUAL-22](#qual-22) | Section 5 |
| Mutants M04' et M14' écrits à la main | [QUAL-22](#qual-22) | Fiche |

---

## 8. Constats détaillés

Chaque fiche indique le niveau, la catégorie, l'origine, la preuve, l'impact, la recommandation et l'estimation. Les commandes se lancent depuis la racine du dépôt, avec les dépendances de `requirements-dev.txt`.

<a id="sec-10"></a>

### 🔴 SEC-10 — Derrière le proxy, un seul visiteur bloque le jeu pour tous
**Niveau** : Critique · **Catégorie** : Sécurité (déni de service) · Disponibilité · **Origine** : P1, 9 déc. ; régression du correctif de SEC-02 (`e5de4af`)

**Constat.** `game/views.py::_client_ip` lit `REMOTE_ADDR`, et `render.yaml` lance `daphne` sans `--proxy-headers`. En production, `REMOTE_ADDR` est l'adresse du proxy pour **tous** les visiteurs : la limite de 3 parties par IP et par heure devient une limite de 3 parties par heure pour tout le site. Le 10 décembre, la réponse du site porte `server: cloudflare` : il y a au moins deux intermédiaires (Cloudflare, puis le proxy de Render) avant Daphne.

**Preuves.**
- `sec10_limite_ip_proxy.py` (branche de P1) : 4 visiteurs différents derrière le même proxy ; le 4e reçoit `/?erreur=limite`. `[FAILLE CONFIRMÉE]` le 10 décembre.
- Le même script montre que `--proxy-headers` ne suffit pas : Daphne retient la **première** adresse de `X-Forwarded-For`, que le client peut écrire.
- `game/tests/test_client_ip.py` : 2 échecs attendus.

**Impact.** Trois parties lancées par n'importe qui, volontairement ou non, ferment le jeu à tous pendant une heure.

**Recommandation.**
1. **Mesurer avant de corriger**, en production : journaliser une fois, pour une requête de test, `REMOTE_ADDR`, `X-Forwarded-For`, `CF-Connecting-IP` et `True-Client-IP`. La recommandation de P1 (« prendre la dernière adresse ») suppose que le proxy de Render n'ajoute pas sa propre adresse en fin de liste. Des retours de la communauté Render décrivent l'inverse. Prendre la dernière adresse redonnerait alors l'adresse du proxy pour tout le monde.
2. Identifier le client par l'en-tête écrit par le dernier intermédiaire de confiance, ou en comptant les proxys depuis la **droite** de `X-Forwarded-For`. Jamais par la première adresse.
3. Garder Daphne sans `--proxy-headers`. Tester avec un en-tête forgé par le client, puis lever les échecs attendus de `test_client_ip.py`.

**Estimation** : 1 h + une mesure en production.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-13"></a>

### 🔴 SEC-13 — Le site en ligne tourne toujours sur la version auditée
**Niveau** : Critique · **Catégorie** : Sécurité · Déploiement · **Origine** : contre-audit, 10 déc.

**Constat.** Les correctifs sont dans le dépôt de l'équipe d'audit (`HazelCunuder/audit-LG`), pas dans le service déployé. Deux requêtes de lecture du 10 décembre le montrent :

| Requête | Attendu avec la version corrigée | Observé en ligne |
|---|---|---|
| `GET /` | `Content-Security-Policy`, cookie CSRF `Secure`, HSTS | Ni CSP, ni HSTS ; `csrftoken` sans `Secure` |
| `GET /healthz/` | 200 (QUAL-11) | **404** |

La recommandation immédiate du premier audit (suspendre ou protéger le site) n'a pas non plus été appliquée.

**Impact.** Les trois failles critiques du premier audit sont exploitables en ligne : partie du joueur suivant visible ([SEC-01](RAPPORT_AUDIT.md#sec-01)), service bloqué par une simple requête ([SEC-02](RAPPORT_AUDIT.md#sec-02)), quota d'IA épuisable par une partie ordinaire ([COUT-01](RAPPORT_AUDIT.md#cout-01)). S'y ajoutent les hautes, dont la page de confidentialité inexacte.

**Recommandation.** Faire fusionner les correctifs dans le dépôt déployé et redéployer, en ayant traité [SEC-10](#sec-10) avant. D'ici là, suspendre le service ou le protéger par mot de passe chez l'hébergeur. Vérifier ensuite les en-têtes et `/healthz/` en ligne.

**Estimation** : 30 min + décision du client.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-20"></a>

### 🟠 QUAL-20 — CI rouge : les tests dépendent du `.env` du développeur
**Niveau** : Haute · **Catégorie** : Qualité (intégration continue) · **Origine** : contre-audit, 10 déc. ; tests ajoutés par COUT-05 (bloc P2)

**Constat.** Le job « Tests et linter » échoue sur l'étape `pytest`, alors que la même suite passe en local (896 tests). Il y a deux causes :
- `config/settings.py` charge `.env` **y compris pendant les tests** (`load_dotenv`), et `config/settings_test.py` ne le neutralise pas. En local, `.env` définit `OPENROUTER_MODELS` ; en CI, il n'y a pas de `.env`.
- `OpenRouterClient` n'a aucun modèle par défaut. Sans `OPENROUTER_MODELS`, il est « non configuré » même avec une clé ([COUT-07](#cout-07)). Les tests de COUT-05 fixent la clé mais pas la liste de modèles.

**Preuve** (reproduction de la CI dans un export propre) :
```bash
git archive HEAD | tar -x -C /tmp/ci && cd /tmp/ci
FAKE_AI=1 DJANGO_SETTINGS_MODULE=config.settings_test pytest -q
# 3 failed, 893 passed
#  BuildAIProviderTests::test_both_keys_put_groq_first_and_openrouter_as_fallback
#  BuildAIProviderTests::test_openrouter_key_only_uses_openrouter_alone
#  AIProviderKeysCheckTests::test_silent_with_one_key_or_with_the_scripted_ai
```
Avec `OPENROUTER_MODELS=m` ajouté à l'environnement, les 896 tests passent.

**Impact.** Tant que la CI est rouge, aucune pull request n'est vérifiée : une vraie régression passerait inaperçue au milieu de cet échec connu. Plus largement, le résultat des tests change d'un poste à l'autre selon son `.env` (clés, modèles, `FAKE_AI`).

**Recommandation.**
- Dans les 3 tests, fixer aussi `OPENROUTER_MODELS` (et `GROQ_MODELS`) dans `mock.patch.dict`.
- Dans `config/settings_test.py`, ne pas dépendre de `.env` : charger `.env` seulement hors tests, ou vider les variables des fournisseurs et fixer `FAKE_AI` explicitement.
- Documenter dans le README une commande locale identique à la CI.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="cout-06"></a>

### 🟠 COUT-06 — Aucun budget global : ≈ 15 parties par jour avant des IA muettes pour tous
**Niveau** : Haute (« Majeure » proposé le 9 déc., relevé ici après le calcul de capacité) · **Catégorie** : Coûts · Disponibilité · **Origine** : P2, revue de COUT-01 (9 déc.)

**Constat.** Le budget de COUT-01 est **par partie** (150 000 jetons). Rien ne limite la consommation de l'ensemble des parties, alors que les quotas gratuits sont partagés :

| Ressource (documentation de Groq, 10 déc.) | Quota | Parties possibles (≈ 41 000 jetons, ≈ 24 appels par partie) |
|---|---|---|
| Groq, jetons par jour et par modèle | 200 000 × 3 modèles | ≈ 14 |
| Groq, requêtes par jour et par modèle | 1 000 × 3 | ≈ 125 (pas le facteur limitant) |
| OpenRouter, compte gratuit | 50 requêtes par jour | ≈ 2 |

Le facteur limitant est donc le nombre de **jetons par jour** : environ **15 parties par jour** pour tout le site. Un seul visiteur, avec la limite de 3 parties par heure ([SEC-12](#sec-12)), consomme environ un cinquième de la capacité du jour en une heure (3 × 41 000 jetons).

**Impact.** Une fois le quota du jour épuisé, toutes les parties se jouent avec des IA muettes et des votes tirés au sort, jusqu'au lendemain. Le joueur voit seulement « IA injoignables », sans savoir que c'est un quota.

**Recommandation.**
- Budget quotidien global, calculé depuis la table `RoundCost`, déjà alimentée ; ou un compteur en mémoire remis à zéro chaque jour. Réglable par variable d'environnement.
- Au-delà du budget : plus de nouvelle partie avec de vraies IA, message clair sur l'accueil (« Les IA ont atteint leur limite du jour »), avertissement dans les journaux.
- Lire les en-têtes `x-ratelimit-remaining-tokens` de Groq pour anticiper.
- Décision du studio : offre payante (Groq Developer), ou parties plus économes.

**Estimation** : 2 h + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-11"></a>

### 🟣 FON-11 — La durée de la phase de la sorcière révèle ses potions restantes
**Niveau** : Majeure · **Catégorie** : Fonctionnel (fuite d'information) · **Origine** : P1, revue de FON-01 (9 déc.) ; présent dans le commit audité

**Constat.** La phase `NUIT_SORCIERE` dure le temps des appels faits à la sorcière IA, soit un appel par potion restante. Sans potion, elle s'achève aussitôt.

**Preuve.** `fon11_duree_phase_sorciere.py` (branche de P1), rejoué le 10 décembre : à décisions identiques, « Nuit — la sorcière » est affichée **0,60 s** avec deux potions, **0,30 s** avec une et **0 s** sans potion. `test_a_witch_without_any_potion_is_invisible` est toujours en échec attendu.

**Impact.** C'est l'information que FON-01 a retirée du compteur, transmise ici par la durée affichée. Avec de vrais modèles (1 à 3 s par appel), l'écart est net.

**Recommandation.** Une durée minimale fixe pour chaque phase de nuit, indépendante du nombre d'appels. C'est un choix de jeu, qui rallonge les nuits : à valider avec le studio, puis vérifier qu'une partie lente reste sous les 45 minutes maximum.

**Estimation** : 1 h + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-06"></a>

### 🟣 RGPD-06 — Adresse IP gardée au-delà de l'heure annoncée
**Niveau** : Majeure · **Catégorie** : RGPD (conservation, exactitude de l'information) · **Origine** : P1, 9 et 10 déc.

**Constat.** La page de confidentialité annonce : « Ton adresse IP : 1 heure en mémoire, puis oubliée. » Or `StartLimiter._prune` (`game/session.py`) ne nettoie que l'adresse qui se présente. L'adresse d'un visiteur qui ne revient pas reste en mémoire jusqu'au redémarrage du serveur.

**Preuve** (horloge simulée) :
```python
lim = StartLimiter(); lim.record("203.0.113.7")
# 24 h plus tard, un autre visiteur :
lim.record("198.51.100.9"); sorted(lim._starts)
# ['198.51.100.9', '203.0.113.7']  → l'adresse du premier visiteur est toujours là
```

**Impact.** L'information donnée aux joueurs est inexacte (RGPD, art. 5.1.e et 13.2.a). Le volume reste faible, mais la promesse est publique.

**Recommandation.** Purger toutes les adresses expirées à chaque appel, ou par un nettoyage périodique, et tester avec une horloge simulée. Rendre aussi atomiques la vérification et l'enregistrement (`allowed` puis `record`), qui laissent deux lancements simultanés dépasser la limite.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-11"></a>

### 🔵 SEC-11 — Le pseudo sert de modèle de remplacement dans `re.sub`
**Niveau** : Mineure (« Haute » le 9 déc., abaissé depuis SEC-04) · **Catégorie** : Sécurité (validation) · Fonctionnel · **Origine** : P1, 9 déc. ; présent dans le commit audité

**Constat.** `_replace_ids_in_message` (`agents/provider.py`) passe le pseudo à `re.sub` comme modèle de remplacement. Un `\` lève une erreur sur chaque message d'IA, et `\g<0>` fait apparaître « human » dans le chat.

**Preuves.**
- `sec11_pseudo_antislash.py` : pseudo `Alex\` → 13 réponses jetées sur 13, 0 message d'IA.
- `test_hostile_pseudos.py` : 11 échecs attendus.
- Depuis SEC-04, l'accueil refuse ces pseudos : `pseudo_error("Alex\\")` renvoie `pseudo-invalide`. La ligne « accepté à l'accueil : True » de la preuve est obsolète ([QUAL-22](#qual-22)).

**Impact.** Plus atteignable par un joueur aujourd'hui. Le défaut reviendrait au moindre assouplissement de la liste blanche (voir [FON-17](#fon-17)).

**Recommandation.** `re.sub(motif, lambda m: pseudo, message)`, puis lever les échecs attendus.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-12"></a>

### 🔵 SEC-12 — 3 parties par heure et par IP, c'est peu
**Niveau** : Mineure · **Catégorie** : Disponibilité · Fonctionnel · **Origine** : P1, 9 déc.

**Constat.** Une partie médiane dure de 5 à 14 minutes (simulation de P1). Un joueur enthousiaste atteint la limite en moins d'une heure, et une famille ou une classe derrière la même box la partage. Le point reste vrai une fois [SEC-10](#sec-10) corrigé.

**Recommandation.** Faire choisir la limite par le studio, en cohérence avec [COUT-06](#cout-06). Un budget quotidien global protège mieux le quota qu'une limite par IP très basse. Rendre la valeur réglable par variable d'environnement : aujourd'hui, elle n'est lue que dans les réglages Django.

**Estimation** : 15 min + décision.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-13"></a>

### 🔵 FON-13 — Partie coupée automatiquement : retour à l'accueil sans explication
**Niveau** : Mineure · **Catégorie** : Fonctionnel (interface) · **Origine** : P1, 9 déc.

**Constat.** `play.js` renvoie à l'accueil sans message quand la connexion est fermée (code 4403, l. 39) ou que l'état n'est plus actif (l. 206). C'est le cas d'une partie abandonnée pour inactivité, pour durée maximale, ou effacée 10 minutes après la fin : l'écran de fin disparaît alors de lui-même.

**Recommandation.** Transmettre la raison de la coupure (code de fermeture, ou état `{"active": false, "reason": …}`) et l'afficher sur l'accueil par un code `?erreur=`, comme les autres messages.

**Estimation** : 45 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-14"></a>

### 🔵 FON-14 — Les IA savent qui est l'humain et le désignent en jeu
**Niveau** : Mineure · **Catégorie** : Fonctionnel (prompts, cohérence du jeu) · **Origine** : P2, revue de PERF-01 (9 déc.). Il était numéroté FON-11 dans `SUIVI_CORRECTIFS_P2.md` ; renuméroté ici, car P1 utilise FON-11.

**Constat.** Le prompt système présente « un joueur humain et d'autres agents IA », et chaque prompt liste « Joueurs vivants : human (Camille), ia_1 (Ines)… » (vérifié le 10 décembre). En jeu réel, une IA a écrit : « Camille, tu es le seul humain : as-tu une piste stratégique à partager ? »

**Impact.** Ce n'est pas une fuite, puisque le joueur sait qu'il joue contre des IA. Mais c'est incohérent : tous les joueurs sont des villageois, et l'humain est mis à part.

**Recommandation.**
- Consigne : ne jamais parler de la nature des joueurs. La consigne AI Act (reconnaître être une IA si on le demande sincèrement) reste inchangée.
- Identifiants neutres et mélangés dans les prompts (`j1` à `j6`), retraduits à la réception. C'est compatible avec la conversion des cibles de FON-03.
- Un test qui vérifie qu'aucun prompt ne contient « human » ni « humain ».

**Estimation** : 1 h.

[↑ Retour à la synthèse](#synthese)

---

<a id="cout-07"></a>

### 🔵 COUT-07 — Clé OpenRouter sans liste de modèles : repli inutilisable et message trompeur
**Niveau** : Mineure · **Catégorie** : Coûts · Configuration · **Origine** : contre-audit, 10 déc. ; conception de COUT-05 (P2)

**Constat.** `GroqClient` a des modèles par défaut, `OpenRouterClient` n'en a aucun. Avec `OPENROUTER_API_KEY` mais sans `OPENROUTER_MODELS`, OpenRouter est écarté sans rien dire. Si c'est la seule clé, le contrôle `game.E002` affiche : « GROQ_API_KEY et OPENROUTER_API_KEY sont vides ». Le message est faux, puisque la clé est renseignée.

**Preuve.** `check --deploy --fail-level ERROR` avec `OPENROUTER_API_KEY=k` et sans `OPENROUTER_MODELS` : erreur `game.E002` avec ce message. C'est aussi la cause technique de [QUAL-20](#qual-20).

**Recommandation.** Donner à `OpenRouterClient` les modèles de `render.yaml` comme valeurs par défaut. Dans les contrôles `W001` et `E002`, nommer la variable qui manque vraiment (clé ou modèles).

**Estimation** : 20 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-21"></a>

### 🔵 QUAL-21 — Journalisation jamais configurée
**Niveau** : Mineure · **Catégorie** : Qualité (exploitation) · **Origine** : contre-audit, 10 déc. ; reste de QUAL-01

**Constat.** QUAL-01 recommandait de « configurer `LOGGING` ». Il n'existe aucune configuration `LOGGING` dans le projet. Sans elle, Python ne fait sortir que les avertissements et les erreurs, sans date, sans niveau et sans nom de module. Les événements de niveau information (« Partie … terminée », « Partie … abandonnée : joueur inactif ») sont perdus.

**Preuve** (réglages de production) :
```text
logger.info("Partie abc terminée")      → rien
logger.warning("Disjoncteur ouvert")     → « Disjoncteur ouvert »
logger.error("Partie abc interrompue")   → « Partie abc interrompue »
```

**Impact.** En production, impossible de suivre le nombre de parties, la raison des abandons ou l'heure d'une alerte. Ce sont pourtant les informations dont COUT-06 et SEC-12 ont besoin.

**Recommandation.** Un `LOGGING` minimal dans `config/settings.py` : sortie standard (lue par Render), format avec date, niveau et module, niveau INFO pour `game`, `agents` et `monitoring`. Ajouter un test qui vérifie qu'un journal INFO de `game.session` est bien émis.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-07"></a>

### 🔵 RGPD-07 — Un journal peut contenir le pseudo du joueur
**Niveau** : Mineure · **Catégorie** : RGPD (journaux) · **Origine** : contre-audit, 10 déc. ; correctif FON-03 (P2)

**Constat.** `_resolve_target` (`agents/provider.py`) journalise « Cible « %s » de %s ramenée à l'identifiant %s » avec le **texte de la cible** écrit par l'IA. Quand une IA vote contre l'humain en écrivant son pseudo (« Camille »), le pseudo du joueur part dans les journaux. La page de confidentialité affirme le contraire (« sans pseudo, message ni adresse IP »), tout comme la règle de QUAL-01.

**Recommandation.** Journaliser seulement l'identifiant retenu et l'IA concernée. Ajouter un test qui vérifie qu'aucun journal ne contient le pseudo humain sur une partie complète.

**Estimation** : 10 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-16"></a>

### 🔵 FON-16 — Coupe-circuit : IA scriptée sans prévenir le joueur
**Niveau** : Mineure · **Catégorie** : Fonctionnel · Transparence (AI Act) · **Origine** : contre-audit, 10 déc. ; correctif COUT-04 (P4)

**Constat.** Quand l'exploitant coupe les appels dans l'admin, `KillSwitchProvider` remplace les IA par l'IA scriptée : 5 phrases fixes, des cibles au hasard. Le joueur n'en est pas informé. Le badge de transparence continue d'afficher le dernier modèle réellement appelé, et la partie devient aléatoire. Par ailleurs, si la table du coupe-circuit est illisible, les appels restent autorisés. Ce choix est documenté, mais à connaître.

**Recommandation.** Indicateur dans l'état diffusé et bandeau « IA réduites temporairement », sur le modèle du bandeau de budget de COUT-01. Badge « IA scriptée » à la place du nom du modèle.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="sec-14"></a>

### 🔵 SEC-14 — Trous du filtre de modération
**Niveau** : Mineure · **Catégorie** : Sécurité · Conformité (modération) · **Origine** : contre-audit, 10 déc. ; reste de SEC-07

**Constat.** Le filtre (`agents/moderation.py`) cible le racisme, l'homophobie et l'antisémitisme évidents. Il laisse passer :

| Message | Bloqué ? |
|---|---|
| « sale arabe », « Heil Hitler », « négro » | ✅ oui |
| « s4le arabe », « n3gro », « sale a r a b e » | ❌ non |
| « salope », « grosse pute », « connard » | ❌ non |
| « va te pendre », « suicide-toi » | ❌ non |

Les mentions légales annoncent pourtant que « les messages contenant des propos haineux sont refusés automatiquement ». Le public est de 15 ans et plus, et les messages des modèles gratuits passent par le même filtre.

**Recommandation.**
- Élargir la liste : insultes sexistes, incitation au suicide, contournements simples par chiffres et espaces.
- Évaluer un modèle de modération appelé côté serveur (Llama Guard est proposé par Groq ; disponibilité et coût à vérifier).
- Prévoir un moyen réel d'interrompre une partie, que les mentions légales promettent ([QUAL-23](#qual-23)).

**Estimation** : 1 h 30.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-17"></a>

### 🔵 FON-17 — Pseudos légitimes refusés : apostrophe typographique, `Œ`, lettres latines étendues
**Niveau** : Mineure · **Catégorie** : Fonctionnel (interface) · **Origine** : contre-audit, 10 déc. ; effet de bord de SEC-04

**Constat.** La liste blanche `[A-Za-zÀ-ÖØ-öø-ÿ0-9' -]` refuse :
- `O’Neil`, avec l'apostrophe typographique que les claviers iOS et macOS insèrent automatiquement ;
- `Œdipe` et les autres mots avec `Œ`, pourtant français ;
- `Łukasz`, `Đorđe` et le tiret insécable de `Anne‑Marie`.

Le message affiché dit pourtant que « les apostrophes et les tirets » sont autorisés : le joueur ne comprend pas pourquoi son pseudo est refusé.

**Recommandation.** Normaliser `’` en `'` et les tirets typographiques en `-` avant la validation. Ajouter `Œœ` et le bloc latin étendu A (U+0100 à U+017F), en gardant la comparaison par squelette contre l'usurpation (SEC-04) et le remplacement littéral ([SEC-11](#sec-11)).

**Estimation** : 20 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-22"></a>

### 🔵 QUAL-22 — Preuves et tests de vérification à remettre à jour
**Niveau** : Mineure · **Catégorie** : Qualité (preuves et tests) · **Origine** : contre-audit, 10 déc.

**Constat.** Plusieurs outils de vérification ne disent plus la vérité sur le code :
1. **`qual03_tests_mutation.py` s'interrompt** sur M04 (`AssertionError`). Les mutants M04 et M14 visent du code modifié par COUT-03 et FON-03.
   - Leurs équivalents réécrits à la main donnent : **M14'** (plus de relance du vote) tué ; **M04'** (salon des loups transmis à un non-loup pendant la nuit) **survit**, aucun test ne le détecte.
   - Ce mutant est sans effet aujourd'hui, puisque seuls les loups sont appelés pendant cette phase. Mais le filet de sécurité a disparu.
2. **Mesures de coût fausses dans `SUIVI_CORRECTIFS_P2.md`.** Depuis QUAL-13, le faux LLM de `cout_mesure_partie.py` plantait à chaque appel, sans bruit. Edilene l'a corrigé le 9 décembre (`56ec8dd`). Les chiffres « par partie » publiés pour COUT-01 et COUT-03 (37 812 → 30 488 jetons, −19 %) ont été mesurés avec le script cassé : les IA n'y parlaient jamais. Mesure juste au 10 décembre : 39 216 jetons d'entrée par partie, 24 appels.
3. **La preuve `sec11_pseudo_antislash.py` est obsolète** : elle affiche « accepté à l'accueil : True » d'après l'ancienne règle, alors que l'accueil refuse ce pseudo depuis SEC-04.
4. **Le travail de P1 n'est pas fusionné** : les 3 preuves et les 5 fichiers de tests (89 tests et 14 échecs attendus) sont restés sur `origin/feat/correction-alex`.

**Recommandation.**
- Fusionner `feat/correction-alex`.
- Réécrire M04 et M14 sur le code actuel, et ajouter le test qui tue M04' : un villageois ne reçoit jamais le salon des loups, quelle que soit la phase.
- Corriger la vérification d'accueil de la preuve SEC-11.
- Corriger les mesures et les « Limites » de COUT-01 et COUT-03 dans le suivi P2.
- Ajouter `qual03_tests_mutation.py` et les preuves de P1 à `run_all.sh`.

**Estimation** : 1 h 30.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-12"></a>

### ⚪ FON-12 — Personnalités rédigées au masculin, aussi pour les IA féminines
**Niveau** : Pas urgente · **Catégorie** : Fonctionnel (prompts) · **Origine** : P2, revue de FON-09 (9 déc.)

**Constat.** Les fragments de personnalité sont au masculin (« charmant, chaleureux », « stratège froid », « très mauvais joueur », « Anxieux ») et sont envoyés tels quels à Ines et Sarah. La ligne de genre (« accorde au féminin ce que tu dis de toi ») limite l'effet, mais le prompt se contredit lui-même.

**Recommandation.** Rédaction épicène quand c'est possible (« tu as du charme », « tu analyses froidement »), sinon une variante féminine par fragment. Ajouter un test sur chaque prénom féminin.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="rgpd-08"></a>

### ⚪ RGPD-08 — Stockage local du navigateur non mentionné
**Niveau** : Pas urgente · **Catégorie** : RGPD (transparence) · **Origine** : contre-audit, 10 déc. ; bandeau de budget de COUT-01 (P2)

**Constat.** `play.js` mémorise dans le `sessionStorage` que le joueur a refermé le bandeau « Limite d'IA atteinte ». La page de confidentialité annonce « seuls deux cookies techniques ». Ce stockage est strictement nécessaire et sans consentement requis, mais il n'est pas mentionné.

**Recommandation.** Une ligne dans la section « Cookies » : nom de la clé, finalité, durée (jusqu'à la fermeture de l'onglet).

**Estimation** : 10 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="fon-15"></a>

### ⚪ FON-15 — À deux joueurs, l'écran reste sur « Nuit — la sorcière » pendant le jour
**Niveau** : Pas urgente · **Catégorie** : Fonctionnel (interface) · **Origine** : contre-audit, 10 déc. ; correctif FON-10 (P3)

**Constat.** Avec deux joueurs en vie, `run_day_cycle` annonce « Pas de vote aujourd'hui » et s'arrête avant de passer en phase de jour. L'écran affiche alors « Nuit — la sorcière » en fond nocturne, juste après « Le jour se lève ».

**Preuve.** Deux joueurs en vie, phase `NUIT_SORCIERE`, puis `run_day_cycle` : la phase affichée reste « Nuit — la sorcière ».

**Recommandation.** Passer en `JOUR_DEBAT` (ou `JOUR_VOTE`) avant l'annonce, avec un test.

**Estimation** : 15 min.

[↑ Retour à la synthèse](#synthese)

---

<a id="qual-23"></a>

### ⚪ QUAL-23 — Documentation en décalage avec le code
**Niveau** : Pas urgente · **Catégorie** : Qualité (documentation) · **Origine** : contre-audit, 10 déc.

**Constat.**
- Le README annonce que « `pytest` lance les 259 tests » : il y en a 896. Il donne aussi l'admin à `https://<hôte>/admin/`, alors que la production utilise `DJANGO_ADMIN_URL`.
- `MAX_GAME_DURATION_S`, `MAX_HUMAN_TIMEOUTS`, `GAME_RETENTION_S` et `MAX_GAMES_PER_IP_PER_HOUR` sont présentés comme « réglables », mais ne sont lus par aucune variable d'environnement et ne figurent pas dans `.env.example`.
- Dans `config/settings.py`, le commentaire de `FAKE_AI` est séparé de son réglage.
- Les mentions légales indiquent que « l'éditeur peut interrompre une partie » : aucun outil ne le permet (seul le coupe-circuit coupe les IA).

**Recommandation.** Mettre à jour le README et `.env.example`. Lire ces réglages avec `env_int` comme `AI_TOKEN_BUDGET`. Replacer le commentaire. Ajouter une action d'admin « interrompre la partie en cours », ou reformuler les mentions légales.

**Estimation** : 30 min.

[↑ Retour à la synthèse](#synthese)
