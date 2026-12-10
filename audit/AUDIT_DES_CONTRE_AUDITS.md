# Audit des contre-audits — Loup-Garou solo contre des agents IA

| | |
|---|---|
| **Client** | Studio Lanterne |
| **Objet** | Évaluer la qualité des quatre audits menés après les corrections, avant d'en fusionner les conclusions |
| **Audits évalués** | **A** Alexandre (`CONTRE_AUDIT.md`, `A_REVERIFIER.md`) · **H** Hazel (`RAPPORT_CONTRE_AUDIT.md`, branche `contre_audit_alex`) · **F** Flora (`RAPPORT_CONTRE_AUDIT.md`, branche `feat/lastAudit_Flora`) · **E** Edilene (`RAPPORT_AUDIT_2.md`) |
| **Code de référence** | `dev`, commit `3178845` (corrections P1 à P4 fusionnées) |
| **Date** | 10 décembre 2026 |
| **Document lié** | `RAPPORT_AUDIT_CONSOLIDE.md` : les 44 constats fusionnés, avec la correspondance des numéros |

---

## 1. Résumé

**Les quatre audits sont sérieux et arrivent à la même conclusion : le jeu ne peut pas être mis en ligne en l'état.** Aucun ne suffit seul : chacun en a manqué une partie importante, et trois contiennent une erreur factuelle qu'un autre a relevée.

| | A | H | F | E |
|---|---|---|---|---|
| **Constats retrouvés**, en tout ou en partie (sur les 44 du rapport consolidé) | 19 | **33** | 26 | 18 |
| **Constats trouvés par lui seul** | 0 (mais 6 constats repris par tous viennent de son travail du 9 déc.) | **11** | 3, dont le plus grave (SEC-13) | 2 |
| **Erreurs factuelles** (section 3) | 1 de périmètre | 1 de recommandation, 1 de gravité | 4, dont 3 constats jugés corrigés trop vite | 3 |
| **Recommandation sûre pour SEC-10** | ✅ mesurer d'abord | ❌ lire la dernière adresse sans mesure | ✅ mesurer d'abord | ⚠️ lire la dernière adresse, mesure en dernier |
| **Site en ligne vérifié** | non | non (exclu volontairement) | **oui** | non |
| **Preuves disponibles pour l'équipe** | en partie (scripts temporaires) | **oui, dans le dépôt** | oui (commandes dans les fiches) | non (hors du dépôt) |

**En une phrase chacun :**
- **H** est l'audit le plus complet et le plus rigoureux, mais il a écarté le site en ligne et recommande une correction de SEC-10 non vérifiée.
- **F** a trouvé le constat le plus grave (le site en ligne tourne sur l'ancienne version) et chiffré la capacité réelle, mais il juge corrigés trop vite plusieurs constats et affirme à tort que les journaux INFO sont perdus.
- **A** est court et sûr dans ses recommandations, et il est à l'origine des principaux nouveaux constats, mais il audite sa propre branche, pas `dev`, et une partie de ses preuves est temporaire.
- **E** confirme les points principaux par une méthode indépendante et apporte des constats d'exploitation propres, mais c'est le moins complet, il partage l'erreur sur les journaux, et ses preuves ne sont pas dans le dépôt.

**Ce que l'équipe doit corriger dans sa façon de faire** (section 8) :
1. une seule numérotation : le même identifiant désigne jusqu'à trois constats différents ;
2. un seul code de référence : `dev` ;
3. des preuves dans le dépôt ;
4. vérifier en conditions de production avant d'affirmer un comportement de production.

---

## 2. Méthode

Chaque audit a été relu en entier, puis comparé aux trois autres et au code actuel.

| Critère | Question posée | Comment |
|---|---|---|
| **Exactitude** | Les constats et les preuves sont-ils vrais sur le code ? | Chaque point contesté entre audits, ou relevé par un seul, revérifié sur le code ou par exécution |
| **Couverture** | Qu'a-t-il trouvé, et manqué ? | Matrice des 44 constats fusionnés (section 4) |
| **Gravité** | Le niveau suit-il l'échelle commune ? | Comparaison des niveaux pour les constats partagés (section 5) |
| **Sûreté des recommandations** | Appliquer la recommandation corrige-t-il sans risque ? | Analyse des recommandations divergentes (section 6) |
| **Preuves** | Un autre membre peut-il les rejouer ? | Emplacement et nature des scripts |
| **Forme** | Le document suit-il le format du premier audit ? | Résumé, échelle, synthèse, plan, fiches |

Les vérifications citées ici ont été faites le 10 décembre sur le commit `3178845`, sans appel aux API d'IA. Sur le site en ligne, deux requêtes de lecture seulement.

---

## 3. Erreurs factuelles relevées

| Audit | Affirmation | Ce que montre la vérification | Conséquence |
|---|---|---|---|
| **F** (QUAL-21) et **E** (QUAL-02) | « Sans configuration `LOGGING`, les journaux INFO sont perdus en production » | En production, le service est lancé par `daphne`, qui appelle `logging.basicConfig(level=INFO, …)` (`daphne/cli.py:234`). Les messages INFO sortent, avec la date. La preuve de F a été exécutée sans Daphne : elle ne reproduit pas la production | Constat ramené à « pas de configuration propre au projet » (H l'avait déjà écarté pour cette raison) |
| **F** | FON-04 « ✅ corrigé, +0 s » | La mesure porte sur le tour **humain**. Un tour d'**IA** commencé en fin de débat dépasse encore de 20 s au plus (A : 199 s pour 180 s ; H : 4 s pour 2,5 s) | Reste suivi par FON-20 |
| **F** | QUAL-11 « ✅ `/healthz/` vérifie le thread de jeu » | Un thread **mort** est détecté, un thread **bloqué** répond 200 (`game/views.py:153-155` ; preuve de H) | Reste suivi par QUAL-24 |
| **F** | FON-02 et PERF-01 « ✅ corrigés » | H montre que le filtre anti-fuite laisse passer 11 paraphrases sur 13, et que l'échéance de 20 s porte sur chaque appel, pas sur le tour (vote d'IA jusqu'à 39 s) | Restes suivis par FON-19 et PERF-02 |
| **H** | Gravité 🟠 pour SEC-10 | Tous les visiteurs sont touchés, sans compétence particulière : c'est la définition de 🔴 dans l'échelle commune | Relevé à 🔴 |
| **H** | SEC-10 : « lire l'entrée la plus à droite de `X-Forwarded-For` » | Le site répond `server: cloudflare` : il y a au moins deux intermédiaires. Personne n'a mesuré la position de l'adresse du client (section 6) | Recommandation remplacée par « mesurer d'abord » |
| **A** | « 3 erreurs `ruff` », « 999 tests » | Vrai sur `feat/correction-alex` (son commit `4a4a6c4`), faux sur `dev` (0 erreur, 896 tests) | Constats valables pour la fusion de sa branche, pas pour le code audité |
| **E** | Actions GitHub en Node 20 à remplacer d'urgence | Le job `gitleaks` est encore passé le 9 décembre | Ramené à de l'hygiène (SEC-20) |
| **E** | QUAL-01 (CI rouge) en 🔵 | Une pull request a déjà été fusionnée malgré l'échec, et la CI ne protège plus rien | Relevé à 🟠 |

**Erreurs du premier audit corrigées par les contre-audits** (à leur crédit) : QUAL-14 recommandait de retirer `django.contrib.messages`, que l'admin exige (F, H) ; les mesures « par partie » publiées dans `SUIVI_CORRECTIFS_P2.md` avaient été faites avec un script cassé (F) ; la preuve `sec04_pseudos_reserves.py` affiche un faux positif (H) ; `fon01_compteur_nuit.py` affiche « FAILLE CONFIRMÉE » même FON-01 corrigé (A).

---

## 4. Couverture

### 4.1 Qui a trouvé quoi

✅ trouvé · ◐ en partie, ou cité comme limite · — absent. Numéros du rapport consolidé.

| Constat | Niveau | A | H | F | E |
|---|---|---|---|---|---|
| SEC-13 Site en ligne sur l'ancienne version | 🔴 | — | — | ✅ | — |
| SEC-10 Limite par IP derrière le proxy | 🔴 | ✅ | ✅ | ✅ | ✅ |
| QUAL-20 CI rouge | 🟠 | ✅ | ✅ | ✅ | ✅ |
| COUT-06 Pas de budget global | 🟠 | ✅ | ✅ | ✅ | — |
| QUAL-02 Une seule partie, gardable | 🟠 | ◐ | ◐ | ◐ | ✅ |
| FON-11 Nuit de la sorcière | 🟣 | ✅ | ✅ | ✅ | — |
| RGPD-06 IP gardée au-delà d'une heure | 🟣 | ✅ | ✅ | ✅ | — |
| RGPD-07 Pseudo et IP dans les journaux | 🟣 | ◐ | ✅ | ◐ | — |
| QUAL-26 Base gratuite et coupe-circuit | 🟣 | — | — | — | ✅ |
| SEC-11 `re.sub` et pseudo | 🔵 | ✅ | — | ✅ | — |
| SEC-12 3 parties par heure | 🔵 | ✅ | — | ✅ | — |
| SEC-14 Trous de la modération | 🔵 | ◐ | ✅ | ✅ | ✅ |
| SEC-15 Admin bloquable à distance | 🔵 | — | ✅ | — | ✅ |
| SEC-16 Compte admin jamais revérifié | 🔵 | — | ✅ | — | — |
| SEC-18 Adresse d'admin par défaut au build | 🔵 | ◐ | — | — | ✅ |
| SEC-19 Tailwind non figé | 🔵 | — | — | — | ✅ |
| SEC-21 Variantes de « Narrateur » | 🔵 | — | ✅ | — | — |
| FON-13 Partie coupée sans explication | 🔵 | ✅ | — | ✅ | — |
| FON-14 Les IA savent qui est l'humain | 🔵 | ✅ | ✅ | ✅ | ✅ |
| FON-16 Coupe-circuit silencieux | 🔵 | — | ✅ | ✅ | ✅ |
| FON-17 Pseudos légitimes refusés | 🔵 | — | — | ✅ | — |
| FON-18 Relance qui perd des votes | 🔵 | — | ✅ | — | — |
| FON-19 Paraphrases non filtrées | 🔵 | — | ✅ | — | — |
| FON-20 Tour d'IA qui dépasse le débat | 🔵 | ✅ | ✅ | — | — |
| PERF-02 Échéance par appel | 🔵 | — | ✅ | — | — |
| COUT-07 OpenRouter sans modèles | 🔵 | — | ✅ | ✅ | — |
| QUAL-21 Échec d'un fournisseur invisible | 🔵 | ✅ | ✅ | ◐ | ◐ |
| QUAL-22 Preuves à remettre à jour | 🔵 | ✅ | ✅ | ✅ | ✅ |
| QUAL-24 `/healthz/` et thread bloqué | 🔵 | — | ✅ | — | — |
| QUAL-28 `aria-live` | 🔵 | — | — | ◐ | ✅ |
| RGPD-09 Autres écarts de la page | 🔵 | — | ✅ | — | — |
| RGPD-10 Interruption promise impossible | 🔵 | — | ✅ | ✅ | ✅ |
| FON-12 Personnalités au masculin | ⚪ | ✅ | ✅ | ✅ | — |
| FON-15 Libellés incohérents | ⚪ | — | ✅ | ✅ | — |
| FON-22 Analyse des réponses | ⚪ | — | ✅ | — | — |
| COUT-08 Budget contourné sans `usage` | ⚪ | — | ✅ | — | — |
| SEC-17 Clé secrète triviale | ⚪ | — | ✅ | — | — |
| SEC-20 Veille des dépendances | ⚪ | — | ✅ | — | ✅ |
| RGPD-08 `sessionStorage` | ⚪ | — | — | ✅ | — |
| QUAL-23 Documentation | ⚪ | ✅ | ✅ | ✅ | — |
| QUAL-25 Pages 400 et 403 | ⚪ | — | ✅ | — | — |
| QUAL-27 Variable mal saisie | ⚪ | — | — | ◐ | ✅ |
| QUAL-29 Petites incohérences | ⚪ | — | ✅ | — | ✅ |
| QUAL-16 Licence | ⚪ | ✅ | ✅ | ✅ | ✅ |

### 4.2 Lecture

- **Seuls 5 constats sur 44 sont trouvés en entier par les quatre audits** : SEC-10, QUAL-20, FON-14, QUAL-22 et QUAL-16. Un audit isolé, même bon, manque donc beaucoup.
- **Le constat le plus grave n'est trouvé que par un audit** : SEC-13 (F). H a exclu toute requête vers le site de production, A et E n'y ont pas pensé. Sans F, l'équipe aurait corrigé le dépôt pendant que le site en ligne restait exposé.
- **H apporte 11 constats que personne d'autre n'a vus**, surtout grâce à des essais qui sortent de la lecture du code : variantes d'attaque, navigateur, compte admin existant, fournisseur qui répond goutte à goutte.
- **E trouve seul les constats d'exploitation** (expiration de la base et coupe-circuit, Tailwind), mais manque des constats majeurs que les trois autres ont : COUT-06, FON-11, RGPD-06 et RGPD-07. C'est le prix de sa méthode : il n'a pas lu les constats de P1 et P2 du 9 décembre.
- **A est à l'origine de 6 constats** (SEC-10, SEC-11, SEC-12, FON-11, FON-13, RGPD-06), relevés dès le 9 décembre et repris par F et H. Son contre-audit n'en ajoute aucun que personne d'autre n'a.

---

## 5. Calibrage de la gravité

### 5.1 Constats partagés

| Constat | A | H | F | E | Retenu | Commentaire |
|---|---|---|---|---|---|---|
| SEC-10 | 🔴 | 🟠 | 🔴 | 🔴 | 🔴 | H sous-évalue selon sa propre échelle |
| QUAL-20 | 🔵 | 🟣 | 🟠 | 🔵 | 🟠 | Écart le plus large. A et E jugent l'effort, pas l'effet : sans CI verte, aucune correction n'est vérifiée |
| COUT-06 | 🟣 | 🟣 | 🟠 | — | 🟠 | Seul F a chiffré la capacité (≈ 15 parties par jour), ce qui justifie le relèvement |
| QUAL-02 | 🟣 | ⚪ (non corrigé) | — | 🟠 | 🟠 | Seul E l'a mesuré (deux adresses occupent le serveur en continu) |
| FON-11 | 🟣 | 🟣 | 🟣 | — | 🟣 | Accord |
| RGPD-06 | 🟣 | 🟣 | 🟣 | — | 🟣 | Accord |
| RGPD-07 | 🟣 | 🟣 | 🔵 | — | 🟣 | F ne voit que le pseudo, pas le journal d'accès de Daphne |
| FON-14 | 🔵 | 🔵 | 🔵 | 🔵 | 🔵 | Accord |
| FON-16 | — | 🔵 | 🔵 | 🔵 | 🔵 | Accord |

### 5.2 Statut des 51 constats du premier audit

| | ✅ Corrigés | 🟡 Partiels | 🔴 Régression | ❌ Ouverts |
|---|---|---|---|---|
| A | 42 | 7 | — | 2 |
| H | 35 | 13 | 1 (QUAL-04) | 2 |
| F | 44 (+ 2 non rejoués) | 3 | — | 2 |
| Consolidé | 34 | 15 | — | 2 |

**Les écarts viennent de la définition de « partiel », pas de désaccords sur les faits.** F classe « corrigé » un constat dont le périmètre est corrigé, et ouvre un nouveau constat pour le reste ; H le classe « partiel ». Les deux sont défendables, mais il faut une règle commune. Le classement de QUAL-04 en « régression » par H est discutable : il n'y avait pas de CI avant ; elle existe et échoue.

---

## 6. Sûreté des recommandations : le cas de SEC-10

C'est le seul point où suivre un audit à la lettre pourrait **laisser la faille ouverte tout en faisant passer les tests**.

| Audit | Recommandation | Risque |
|---|---|---|
| H | Lire l'entrée la plus à droite de `X-Forwarded-For` | Si le proxy de Render (derrière Cloudflare) ajoute sa propre adresse en fin de liste, tous les visiteurs partagent de nouveau la même adresse. Les tests passent, car ils simulent la même hypothèse |
| E | Lire la dernière entrée, « vérifier le format réel sur Render » en dernier point | Même risque si la vérification est faite après coup, ou pas du tout |
| A | Mesurer d'abord ; `CF-Connecting-IP` si la mesure le confirme ; sources citées, dont une discussion Render de 2021 qui dit l'inverse | Aucun : rien n'est corrigé avant la mesure |
| F | Mesurer d'abord ; compter les proxys depuis la droite ; jamais la première adresse | Aucun |

**Recommandation retenue** : celle de A et F. Une correction de SEC-10 qui lit la dernière adresse ne doit pas être fusionnée avant un relevé des en-têtes réels en production.

Les autres recommandations des quatre audits sont sûres. Les seules qui demandent une décision du studio sont signalées comme telles par tous : multi-parties, budget, durée des nuits, licence.

---

## 7. Fiches par audit

### A — Alexandre (`CONTRE_AUDIT.md`, 152 lignes, et `A_REVERIFIER.md`)

| Critère | Appréciation |
|---|---|
| Exactitude | Bonne. Une erreur de périmètre : constats propres à sa branche présentés comme ceux du code audité |
| Couverture | Moyenne : 19 constats sur 44, aucun nouveau par rapport à son travail du 9 décembre |
| Gravité | Correcte, sauf QUAL-20 sous-évalué |
| Recommandations | **Les plus sûres** : la mise en garde sur SEC-10, sources à l'appui, est le meilleur apport du document |
| Preuves | Faibles en partie : 4 constats reposent sur des scripts laissés dans un dossier temporaire, effacé au prochain nettoyage (`A_REVERIFIER.md` § 5) |
| Forme | Très lisible et directement actionnable (ordre, bloc, effort). Ne suit pas le format du premier audit (pas de fiches, pas d'échelle rappelée) |

**Points forts** : à l'origine de SEC-10, FON-11 et RGPD-06 ; met en garde contre les preuves trompeuses (FON-01, mutant M13) ; liste des hypothèses réfutées, qui évite de refaire le travail ; transparent sur les erreurs `ruff` introduites par son propre commit.

**À améliorer** : auditer `dev`, pas une branche de travail ; réécrire dans le dépôt les preuves temporaires ; tester l'admin, le site en ligne et le coupe-circuit, absents du document.

### H — Hazel (`RAPPORT_CONTRE_AUDIT.md`, 312 lignes)

| Critère | Appréciation |
|---|---|
| Exactitude | **Très bonne**. A écarté à juste titre le constat sur les journaux INFO en lisant le code de Daphne, et signalé un faux positif dans les preuves |
| Couverture | **La meilleure** : 33 constats sur 44, dont 11 qu'elle est seule à avoir |
| Gravité | Une sous-évaluation importante (SEC-10 en 🟠) ; classement en « partiel » plus strict que les autres |
| Recommandations | Une non sûre (SEC-10, section 6). Les autres sont précises et chiffrées |
| Preuves | **Les meilleures** : scripts rangés par thème dans `audit/preuves/contre_audit/`, avec un README ; navigateur (Playwright, trois largeurs, axe-core) ; tentatives de contournement pour chaque correctif |
| Forme | Proche du premier audit ; statut des 51 constats détaillé par catégorie |

**Points forts** : relecture indépendante des fusions et des verrous (aucune perte de code, aucun interblocage) ; seule à vérifier le compte admin existant (SEC-16), avec une action immédiate pour le studio ; seule à repérer le journal d'accès de Daphne.

**À améliorer** : ne pas exclure le site en ligne (deux requêtes de lecture suffisaient pour SEC-13) ; appliquer son échelle à la lettre ; ne pas recommander une correction dépendant d'une hypothèse qu'elle signale elle-même comme non vérifiée (section 8 de son rapport).

### F — Flora (`RAPPORT_CONTRE_AUDIT.md`, 725 lignes)

| Critère | Appréciation |
|---|---|
| Exactitude | Bonne sur les nouveaux constats, **trop indulgente** sur le suivi : 4 constats déclarés corrigés gardent un reste démontré par d'autres. Une affirmation fausse (journaux INFO) |
| Couverture | Bonne : 26 constats sur 44, dont **le plus grave** (SEC-13) |
| Gravité | **La mieux calibrée**, avec des relèvements justifiés par des chiffres (COUT-06) |
| Recommandations | Sûres, dont SEC-10 (mesurer d'abord) |
| Preuves | Commandes de reproduction dans chaque fiche ; reprend les preuves de P1 ; mais pas de scripts nouveaux rangés dans le dépôt |
| Forme | **La plus fidèle au premier audit** : résumé, échelle, synthèse cliquable, plan par lots, fiches, objectifs chiffrés |

**Points forts** : seule à vérifier le site en ligne ; calcul de capacité à partir des quotas réels de Groq ; corrige des erreurs de l'équipe (mesures fausses du suivi P2, QUAL-14 du premier audit) ; renumérotation expliquée des doublons.

**À améliorer** : rejouer chaque correctif avec une variante d'attaque avant de le déclarer corrigé, comme H ; vérifier un comportement de production dans les conditions de production (Daphne pour les journaux).

### E — Edilene (`RAPPORT_AUDIT_2.md`)

| Critère | Appréciation |
|---|---|
| Exactitude | Bonne sur ses constats propres. Deux affirmations fausses ou exagérées (journaux INFO, actions en Node 20) |
| Couverture | **La plus faible** : 18 constats sur 44. Manque COUT-06, FON-11, RGPD-06, RGPD-07, SEC-13 |
| Gravité | QUAL-20 sous-évalué ; QUAL-02 bien relevé grâce à une mesure |
| Recommandations | SEC-10 à risque (section 6) ; les autres sont sûres |
| Preuves | Scripts reproductibles et sorties de référence (Daphne réel derrière un faux proxy, 45 parties simulées), mais **hors du dépôt** : l'équipe ne peut pas les rejouer |
| Forme | Format du premier audit respecté ; numérotation indépendante, qui recoupe celle des autres |

**Points forts** : méthode indépendante, qui confirme sans biais les constats principaux ; seule mesure de l'occupation du serveur (QUAL-02) ; constats d'exploitation que personne n'a vus (QUAL-26, SEC-19).

**À améliorer** : partir aussi des constats déjà relevés par l'équipe (P1 et P2 du 9 décembre) ; publier les preuves dans `audit/preuves/` ; vérifier le lancement de production avant d'affirmer un comportement de production.

---

## 8. Problèmes communs à l'équipe

| Problème | Constat | Effet | Recommandation |
|---|---|---|---|
| **Numérotation** | Chaque audit numérote seul. FON-11 désigne trois constats différents (nuit de la sorcière, IA qui connaissent l'humain, durée des phases) ; SEC-11, SEC-12, SEC-13, FON-13, FON-14 et QUAL-21 désignent chacun deux constats différents | Risque de corriger le mauvais constat, commits `fix(<ID>)` ambigus | Adopter la numérotation du rapport consolidé ; tenir un registre unique des identifiants avant d'en créer |
| **Code de référence** | A audite `feat/correction-alex`, les autres `dev` | Constats valables sur une branche seulement | Toujours auditer `dev`, citer le commit |
| **Fichiers en conflit** | H et F ont tous deux écrit `audit/RAPPORT_CONTRE_AUDIT.md`, sur deux branches différentes | Conflit à la fusion, un des deux rapports écrasé | Un nom par auteur, ou le seul rapport consolidé dans `dev` |
| **Preuves dispersées** | Dans le dépôt (H), sur une branche non fusionnée (A), en partie temporaires (A), inline (F), hors du dépôt (E) | Les constats ne sont pas rejouables par tous | `audit/preuves/` sur `dev`, un README, ajout à `run_all.sh` |
| **Production non vérifiée** | Un seul audit a regardé le site en ligne ; aucun n'a relevé les en-têtes du proxy | Le constat le plus grave a failli passer ; la correction de SEC-10 repose sur une hypothèse | Une vérification de production (lecture seule) dans chaque audit |
| **Comportement de production supposé** | Deux audits ont conclu à des journaux perdus sans lancer Daphne | Faux constat repris par deux personnes | Rejouer avec la commande de `render.yaml` |
| **Définition de « corrigé »** | De 34 à 44 constats corrigés selon l'auditeur | Chiffres clés incomparables d'un rapport à l'autre | Règle commune : corrigé = périmètre du constat ; reste = nouveau constat lié |
| **Limites partagées** | Aucun appel réel aux IA, aucun lecteur d'écran, aucun navigateur autre que Chromium | Le comportement réel des modèles (fuites, paraphrases) reste inconnu | Une dizaine de parties réelles avant publication, avec le suivi des coûts |

---

## 9. Conclusion et suite

1. **Utiliser le rapport consolidé** comme seul document de travail : il réunit les 44 constats, corrige les erreurs relevées ici et fixe la numérotation.
2. **Ne pas fusionner de correction de SEC-10** avant le relevé des en-têtes en production.
3. **Traiter SEC-13 tout de suite** : c'est une décision d'exploitation, pas de code.
4. **Pour le prochain audit** : un seul code de référence, une seule numérotation, des preuves dans le dépôt, une vérification de production en lecture seule, et un relecteur qui rejoue les constats d'un autre avant publication. C'est cette relecture croisée qui a corrigé les erreurs de ce tour.
