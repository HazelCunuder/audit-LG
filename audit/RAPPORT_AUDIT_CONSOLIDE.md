# Rapport d'audit consolidé — Loup-Garou solo contre des agents IA

| | |
|---|---|
| **Client** | Studio Lanterne |
| **Dépôt audité** | `HazelCunuder/audit-LG`, branche `dev`, commit `3178845` (9 déc. 2026) : corrections P1 à P4 fusionnées. C'est toujours l'état de `dev` le 10 décembre. |
| **Date** | 10 décembre 2026 |
| **Sources réunies** | Les quatre audits menés sur ce commit après les corrections (section 2), et le premier audit (`RAPPORT_AUDIT.md`) |
| **Méthode** | Fusion des constats, dédoublonnage, **vérification sur le code actuel** de chaque point contesté ou relevé par un seul audit, une seule numérotation |
| **Site en ligne** | Deux requêtes de lecture (`/` et `/healthz/`) le 10 décembre, aucune tentative d'attaque |

---

## 1. Résumé

**Peut-on mettre le jeu en ligne en l'état ? Non.** Les quatre audits arrivent à la même conclusion, et la vérification de ce rapport la confirme.

**Ce qui va bien.** Les corrections ont transformé le prototype :
- les 3 failles critiques du premier audit sont corrigées dans le dépôt ;
- le coût d'une partie est divisé par 7,7 (≈ 300 000 → ≈ 39 000 jetons d'entrée) ;
- la suite de tests est passée de 259 à 896 tests (97 % de couverture) ;
- `check --deploy`, `ruff` et `pip-audit` ne signalent plus rien ;
- aucun secret dans l'historique (plus de 200 commits).

**Ce qui bloque :**
1. 🔴 **Le site en ligne tourne toujours sur l'ancienne version** ([SEC-13](#sec-13)). Vérifié le 10 décembre : ni CSP ni HSTS, cookie CSRF sans `Secure`, `/healthz/` en 404. Les failles critiques du premier audit y restent exploitables.
2. 🔴 **La limite de 3 parties par adresse IP s'applique à tout le site derrière le proxy de Render** ([SEC-10](#sec-10)) : trois parties lancées par n'importe qui ferment le jeu à tous pendant une heure.
3. 🟠 **La CI est rouge** ([QUAL-20](#qual-20)) : aucune pull request n'est vérifiée.
4. 🟠 **La capacité réelle est très faible** :
   - le quota gratuit d'IA permet ≈ 15 parties par jour pour tout le site ([COUT-06](#cout-06)) ;
   - le serveur ne joue qu'une partie à la fois, et deux visiteurs suffisent à l'occuper en continu ([QUAL-02](#qual-02)).

Viennent ensuite 4 constats majeurs : le secret de la sorcière, deux écarts avec la page de confidentialité et l'expiration de la base gratuite. Puis 23 mineurs et 12 pas urgents.

### Échelle de gravité (5 niveaux, celle du premier audit)

| Niveau | Définition | Quand corriger |
|---|---|---|
| 🔴 **Critique** | Exploitable aujourd'hui sans compétence particulière ; atteint d'autres joueurs ou la disponibilité du service pour tous | Immédiatement, avant toute mise en ligne |
| 🟠 **Haute** | Risque réel et prouvé (non-conformité, fuite d'information de jeu, coût ou blocage du service), sans condition particulière | Avant la publication |
| 🟣 **Majeure** | Défaut réel, mais qui demande une condition particulière ou dont l'impact est limité | Avant ou juste après la publication |
| 🔵 **Mineure** | Robustesse, confort de jeu, qualité ou dette technique, à faible impact | À planifier |
| ⚪ **Pas urgente** | Amélioration ou hygiène sans impact actuel | Quand le temps le permet |

### Chiffres clés

**Les 51 constats du premier audit** (détail en section 4)

| État | Nombre |
|---|---|
| ✅ Corrigés selon les quatre audits | 34 |
| 🟡 Corrigés, avec un reste suivi par un nouveau constat de ce rapport | 15 |
| ❌ Ouverts, en attente d'une décision du studio | 2 (QUAL-02, QUAL-16) |

**Constats de ce rapport**

| Niveau | Nombre | Effort estimé |
|---|---|---|
| 🔴 Critique | 2 | 1 h 30 (+ mesure en production et décision de déploiement) |
| 🟠 Haute | 3 | 4 h 30 (+ décisions de budget et de capacité) |
| 🟣 Majeure | 4 | 2 h 30 (+ décisions de jeu et de budget) |
| 🔵 Mineure | 23 | 16 h 00 |
| ⚪ Pas urgente | 12 | 4 h 55 |
| **Total** | **44** | **≈ 29 h 25** |

<a id="synthese"></a>

### Tableau de synthèse

La colonne « Sources » renvoie aux audits de la section 2 : **A** Alexandre, **H** Hazel, **F** Flora, **E** Edilene (rapport n° 2). La correspondance des numéros est en section 3.

| ID | Niveau | Constat | Recommandation | Sources | Estimation |
|---|---|---|---|---|---|
| [SEC-13](#sec-13) | 🔴 | Le site en ligne tourne sur la version auditée le 8 décembre | Suspendre ou protéger le site, puis déployer la version corrigée | F | 30 min + décision |
| [SEC-10](#sec-10) | 🔴 | Derrière le proxy, la limite par IP s'applique à tout le site | Mesurer les en-têtes en production, puis identifier le client depuis la droite de `X-Forwarded-For` ou par l'en-tête de la plateforme | A H F E | 1 h + mesure |
| [QUAL-20](#qual-20) | 🟠 | CI rouge : tests dépendants du `.env` local, un test instable | Tests indépendants de l'environnement | A H F E | 30 min |
| [COUT-06](#cout-06) | 🟠 | Aucun budget global : ≈ 15 parties par jour, puis IA muettes pour tous | Budget quotidien, message sur l'accueil, décision d'offre | A H F | 2 h + décision |
| [QUAL-02](#qual-02) | 🟠 | Une seule partie pour tout le serveur, que deux visiteurs peuvent garder en continu | Décision : une partie assumée (durée, file d'attente) ou plusieurs parties | A H F E (premier audit) | 2 h ou 1 à 2 j |
| [FON-11](#fon-11) | 🟣 | La durée de la phase de la sorcière, et le bandeau « IA injoignables » la nuit, révèlent ses potions | Durée fixe des phases de nuit ; bandeau figé la nuit | A H F | 1 h + décision |
| [RGPD-06](#rgpd-06) | 🟣 | Adresse IP gardée au-delà de l'heure annoncée | Purger toutes les adresses expirées | A H F | 30 min |
| [RGPD-07](#rgpd-07) | 🟣 | Pseudo du joueur et adresses IP dans les journaux, contrairement à la page de confidentialité | Journaliser l'identifiant seul ; couper le journal d'accès de Daphne | A H F | 30 min |
| [QUAL-26](#qual-26) | 🟣 | La base gratuite expire après 30 jours, et le coupe-circuit des IA avec elle | Coupe-circuit aussi par variable d'environnement ; décision de budget | E | 30 min + décision |
| [SEC-11](#sec-11) | 🔵 | Le pseudo sert de modèle dans `re.sub` | Remplacement littéral | A F | 15 min |
| [SEC-12](#sec-12) | 🔵 | 3 parties par heure et par adresse, c'est peu | Limite fixée par le studio, réglable | A F | 15 min + décision |
| [SEC-14](#sec-14) | 🔵 | Trous du filtre de modération | Normalisation, liste élargie, modèle de modération | H F E | 1 h 30 |
| [SEC-15](#sec-15) | 🔵 | L'admin peut être bloquée à distance (blocage par identifiant) | Identifiant non trivial, délai progressif | H E | 30 min |
| [SEC-16](#sec-16) | 🔵 | Un compte admin créé avant le correctif n'est jamais revérifié | Changer le mot de passe en production ; vérifier au build | H | 20 min |
| [SEC-18](#sec-18) | 🔵 | Adresse d'admin par défaut : simple avertissement, le build passe | Erreur hors DEBUG | A E | 15 min |
| [SEC-19](#sec-19) | 🔵 | Exécutable Tailwind téléchargé sans version figée | Version figée, empreinte vérifiée | E | 15 min |
| [SEC-21](#sec-21) | 🔵 | Variantes de « Narrateur » acceptées ; auteur humain non distingué dans le prompt | Compléter la liste ; préfixe d'auteur | H | 45 min |
| [FON-13](#fon-13) | 🔵 | Partie coupée : retour à l'accueil sans explication | Transmettre et afficher la raison | A F | 45 min |
| [FON-14](#fon-14) | 🔵 | Les IA savent qui est l'humain et le disent | Identifiants neutres, consigne, test | A H F E | 1 h 30 |
| [FON-16](#fon-16) | 🔵 | Coupe-circuit : IA scriptée sans prévenir le joueur | Bandeau, badge « IA scriptée » | H F E | 30 min |
| [FON-17](#fon-17) | 🔵 | Pseudos légitimes refusés (`’`, `Œ`, lettres latines étendues) | Normaliser, élargir la liste blanche | F | 20 min |
| [FON-18](#fon-18) | 🔵 | La relance anti-fuite fait perdre des votes valides | Filtrer le débat seulement | H | 15 min |
| [FON-19](#fon-19) | 🔵 | Le filtre anti-fuite laisse passer 11 paraphrases sur 13 | Retirer « Tes alliés loups » le jour, ou filtrer mieux | H | 45 min |
| [FON-20](#fon-20) | 🔵 | Un tour d'IA commencé en fin de débat le dépasse de 20 s | Borner le tour d'IA au temps restant | A H | 30 min |
| [PERF-02](#perf-02) | 🔵 | L'échéance de 20 s porte sur chaque appel, pas sur le tour | Échéance par tour | H | 1 h |
| [COUT-07](#cout-07) | 🔵 | Clé OpenRouter sans liste de modèles : repli inutilisable, message faux | Modèles par défaut, message précis | H F | 20 min |
| [QUAL-21](#qual-21) | 🔵 | L'échec d'un fournisseur d'IA ne laisse aucune trace | Journaliser statut et cause | A H | 45 min |
| [QUAL-22](#qual-22) | 🔵 | Preuves et tests de vérification à remettre à jour ; travail de P1 non fusionné | Fusionner, réécrire, rejouer | A H F E | 1 h 30 |
| [QUAL-24](#qual-24) | 🔵 | `/healthz/` ne voit pas un thread de jeu bloqué | Horodater la progression | H | 1 h |
| [QUAL-28](#qual-28) | 🔵 | Fils de discussion relus en entier par les lecteurs d'écran (à vérifier) | N'ajouter que les nouveaux messages | E (F en limite) | 1 h 30 |
| [RGPD-09](#rgpd-09) | 🔵 | Autres écarts de la page de confidentialité | Table d'axes déclarée et purgée, liste des données complète | H | 30 min |
| [RGPD-10](#rgpd-10) | 🔵 | Les mentions légales promettent d'interrompre une partie : aucun outil ne le permet | Action d'admin ou retrait de la phrase | H F E | 45 min |
| [FON-12](#fon-12) | ⚪ | Personnalités au masculin pour des IA féminines | Rédaction épicène | A H F | 30 min |
| [FON-15](#fon-15) | ⚪ | Libellés de phase et de fin incohérents | Corriger la phase et les libellés | H F | 25 min |
| [FON-22](#fon-22) | ⚪ | Réponses d'IA : JSON cité pris pour la réponse ; message de 500 car. qui en fait 660 | Analyse plus stricte | H | 40 min |
| [COUT-08](#cout-08) | ⚪ | Budget contourné par une réponse sans champ `usage` | Estimer les jetons manquants | H | 30 min |
| [SEC-17](#sec-17) | ⚪ | Clé secrète `" "` ou `"a"` acceptée hors DEBUG | Longueur minimale | H | 10 min |
| [SEC-20](#sec-20) | ⚪ | Veille des dépendances et des outils incomplète | `pip-audit` planifié, outils figés, actions à jour | H E | 40 min |
| [RGPD-08](#rgpd-08) | ⚪ | Stockage de session du navigateur non mentionné | Une ligne dans la page | F | 10 min |
| [QUAL-23](#qual-23) | ⚪ | Documentation en décalage avec le code | README, `.env.example`, réglages | A H F | 30 min |
| [QUAL-25](#qual-25) | ⚪ | Pages 400 et 403 de Django sans style sous la CSP | Gabarits du jeu | H | 20 min |
| [QUAL-27](#qual-27) | ⚪ | Une variable de durée mal saisie empêche le démarrage | Lecture tolérante | E | 15 min |
| [QUAL-29](#qual-29) | ⚪ | Petites incohérences de journalisation et de code | Voir la fiche | H E | 45 min |
| [QUAL-16](#qual-16) | ⚪ | Pas de licence | Décision du studio | A H F E (premier audit) | — |

---

## 2. Sources et méthode

### Audits réunis

| Code | Document | Branche, commit | Auteur | Contenu |
|---|---|---|---|---|
| **A** | `audit/CONTRE_AUDIT.md` et `audit/A_REVERIFIER.md` | `contre_audit_alex` (`41c3240`), `feat/correction-alex` (`4a4a6c4`) | Alexandre Crestien (P1) | Suivi des 51 constats, 11 nouveaux constats, points à revérifier |
| **H** | `audit/RAPPORT_CONTRE_AUDIT.md` | `contre_audit_alex` (`82e0625`) | Hazel Cunuder | Contre-audit complet, 18 nouveaux constats, essais au navigateur |
| **F** | `audit/RAPPORT_CONTRE_AUDIT.md` | `feat/lastAudit_Flora` (`ed7972a`) | Flora | Contre-audit complet, 21 constats, état du site en ligne, quotas des fournisseurs |
| **E** | `audit/RAPPORT_AUDIT_2.md` | `feat/p4-securite-outillage` (`efd4000`) | Edilene (P4) | Audit mené sans les rapports précédents, 16 constats, scripts de preuve |

Les quatre audits portent sur le même code : le commit `3178845` de `dev`. Seuls des fichiers de `audit/` ont changé depuis.

### Comment ce rapport a été construit

1. **Fusion** : chaque constat des quatre audits est rattaché à une seule fiche. Les doublons sont réunis, et la fiche cite toutes ses sources.
2. **Numérotation** : celle de F, la plus complète, est gardée quand c'est possible. Les autres constats reçoivent un numéro libre dans leur catégorie. La correspondance est en section 3.
3. **Vérification** : chaque point **contesté** entre audits, ou **relevé par un seul audit**, a été revérifié sur le code actuel (lecture du code cité, ou exécution). Les résultats qui changent un constat sont en section 3.2.
4. **Gravité** : en cas de désaccord, le niveau le plus élevé justifié par une preuve est retenu, et l'écart est signalé.
5. **Aucun appel** aux API d'IA. Sur le site en ligne, deux requêtes de lecture seulement.

---

## 3. Correspondance et arbitrages

### 3.1 Correspondance des numéros

Un même numéro désigne parfois des constats différents d'un audit à l'autre (par exemple FON-11, FON-14, SEC-11). Ce tableau fait foi.

| Ce rapport | A | H | F | E |
|---|---|---|---|---|
| SEC-10 | SEC-10 | SEC-10 | SEC-10 | SEC-01 |
| SEC-13 | — | — | SEC-13 | — |
| QUAL-20 | QUAL-04 | QUAL-20 | QUAL-20 | QUAL-01 |
| COUT-06 | COUT-06 | COUT-06 | COUT-06 | — |
| QUAL-02 | QUAL-02 | QUAL-02 | QUAL-02 | FON-01 |
| FON-11 | FON-11, FON-14 | FON-13 | FON-11 | — |
| RGPD-06 | RGPD-06 | RGPD-06 (point 2) | RGPD-06 | — |
| RGPD-07 | RGPD-07 | RGPD-06 (point 1) | RGPD-07 | — |
| QUAL-26 | — | — | — | QUAL-04 |
| SEC-11 | SEC-11 | — | SEC-11 | — |
| SEC-12 | SEC-12 | — | SEC-12 | — |
| SEC-14 | — | SEC-07 (partiel) | SEC-14 | SEC-04 |
| SEC-15 | — | SEC-11 | — | SEC-05 |
| SEC-16 | — | SEC-12 | — | — |
| SEC-18 | § 2, ligne 5 | — | — | SEC-02 |
| SEC-19 | — | — | — | SEC-03 |
| SEC-21 | — | SEC-04 (partiel) | — | — |
| FON-13 | FON-13 | — | FON-13 | — |
| FON-14 | FON-15 | FON-11 | FON-14 | FON-02 |
| FON-16 | — | IA-03 | FON-16 | IA-01 |
| FON-17 | — | — | FON-17 | — |
| FON-18 | — | FON-14 | — | — |
| FON-19 | — | FON-02 (partiel) | — | — |
| FON-20 | FON-04 (partiel) | FON-04 (partiel) | — | — |
| PERF-02 | — | PERF-01 (partiel) | — | — |
| COUT-07 | — | QUAL-20 (effet secondaire) | COUT-07 | — |
| QUAL-21 | QUAL-01 (partiel) | QUAL-01 (partiel) | QUAL-21 (en partie) | QUAL-02 (en partie) |
| QUAL-22 | QUAL-03 | QUAL-22 | QUAL-22 | QUAL-01 (en partie) |
| QUAL-24 | — | QUAL-21 | — | — |
| QUAL-28 | — | — | limites | QUAL-03 |
| RGPD-09 | — | RGPD-06 (points 3 et 4) | — | — |
| RGPD-10 | — | RGPD-06 (point 5) | QUAL-23 (en partie) | RGPD-01 |
| FON-12 | FON-12 | FON-12 | FON-12 | — |
| FON-15 | — | FON-15 | FON-15 | — |
| FON-22 | — | FON-16 | — | — |
| COUT-08 | — | COUT-07 | — | — |
| SEC-17 | — | SEC-13 | — | — |
| SEC-20 | — | SEC-14 | — | QUAL-07 (en partie) |
| RGPD-08 | — | — | RGPD-08 | — |
| QUAL-23 | QUAL-06 (partiel) | QUAL-24 | QUAL-23 | — |
| QUAL-25 | — | QUAL-25 | — | — |
| QUAL-27 | — | — | QUAL-23 (en partie) | QUAL-05 |
| QUAL-29 | — | QUAL-23 | — | QUAL-07 |
| QUAL-16 | QUAL-16 | QUAL-16 | QUAL-16 | QUAL-06 |

### 3.2 Points contestés, et ce que montre le code

| Sujet | Désaccord | Vérification sur le code actuel | Décision |
|---|---|---|---|
| Journaux de niveau INFO | F et E : « perdus faute de `LOGGING` ». H : constat écarté | En production, le service est lancé par `daphne`, qui appelle `logging.basicConfig(level=INFO, …)` (`daphne/cli.py:234`). Les messages INFO sortent, avec la date | **F et E se trompaient** pour la production. Seuls restent l'absence de configuration propre au projet et les échecs invisibles d'un fournisseur ([QUAL-21](#qual-21)) |
| Correction de SEC-10 | Lire la **dernière** adresse de `X-Forwarded-For` (H, et la première version de A) ou **mesurer d'abord** (A, F) | Le site répond `server: cloudflare` : il y a au moins deux intermédiaires (Cloudflare, puis le proxy de Render). La position de l'adresse du client n'est documentée nulle part officiellement | **Mesurer d'abord**. Une correction qui lit la dernière adresse passe ses tests, mais peut retenir l'adresse d'un proxy en production |
| Journal d'accès | H : Daphne écrit l'adresse IP de chaque requête | Confirmé : sans `--access-log`, Daphne écrit le journal d'accès sur la sortie standard dès la verbosité 1, valeur par défaut (`daphne/cli.py:243-251`) | Retenu dans [RGPD-07](#rgpd-07) |
| FON-04 | F : « +0 s, corrigé ». A et H : un tour d'IA dépasse le débat | F a mesuré le tour **humain**, A et H le tour d'une **IA** : les deux mesures sont justes | Reste suivi par [FON-20](#fon-20) |
| `/healthz/` (QUAL-11) | F : corrigé. H : ne voit rien | `game/views.py:153-155` détecte un thread **mort**, pas un thread **bloqué** | Corrigé pour le cas prévu ; le reste est [QUAL-24](#qual-24) |
| Gravité de SEC-10 | 🟠 (H), 🔴 (F, E) | Tous les visiteurs sont touchés, sans compétence particulière | 🔴 |
| Gravité de QUAL-20 | 🔵 (E), 🟣 (H), 🟠 (F) | Une PR a déjà été fusionnée malgré l'échec | 🟠 |
| Gravité de COUT-06 | 🟣 (A, H), 🟠 (F) | Le calcul de capacité de F (≈ 15 parties par jour) repose sur les quotas publiés par Groq | 🟠 |
| Gravité de QUAL-02 | 🟣 (premier audit), 🟠 (E) | Simulation de 45 parties (E) : une adresse occupe le serveur ≈ 38 min par heure ; deux suffisent pour l'occuper en continu | 🟠 |
| Actions GitHub en Node 20 | E : à monter de version | Le job `gitleaks` est encore passé le 9 décembre | Hygiène seulement ([SEC-20](#sec-20)) |

### 3.3 Constats vérifiés pour ce rapport

| Constat | Vérification |
|---|---|
| [SEC-13](#sec-13) | `curl -I` du site le 10 décembre : pas de `Content-Security-Policy` ni de `Strict-Transport-Security`, cookie `csrftoken` sans `Secure`, `/healthz/` en 404 |
| [RGPD-06](#rgpd-06) | `StartLimiter._prune(ip, now)` (`game/session.py:127-132`) ne nettoie que l'adresse passée en paramètre |
| [RGPD-07](#rgpd-07) | `agents/provider.py:409` journalise le texte de la cible ; journal d'accès de Daphne actif par défaut |
| [SEC-11](#sec-11) | `agents/provider.py:378` : `re.sub(…, player["pseudo"], message)` |
| [SEC-17](#sec-17) | `config/settings.py:23` : `if not SECRET_KEY` accepte `" "` |
| [SEC-15](#sec-15) | `AXES_LOCKOUT_PARAMETERS = ["username"]` (`config/settings.py:92`) |
| [QUAL-20](#qual-20) | Exécution GitHub `48340826201` du 9 décembre : « Tests et linter » en échec ; dépendances et secrets réussis |

---

## 4. Les 51 constats du premier audit

Les trois contre-audits ne classent pas tous les constats de la même façon : un constat corrigé dans son périmètre, mais avec un défaut voisin, est « corrigé » pour F et « partiel » pour H. Ce rapport considère un constat comme **corrigé** quand son périmètre l'est, et suit le reste par un nouveau constat.

| État | Constats |
|---|---|
| ✅ Corrigés selon les quatre audits (34) | SEC-01, SEC-03, SEC-06, SEC-08, SEC-09, COUT-01, COUT-02, COUT-03, COUT-04, COUT-05, RGPD-02, RGPD-03, RGPD-04, RGPD-05, IA-01, IA-02, FON-03, FON-05, FON-06, FON-07, FON-08, FON-09, FON-10, QUAL-05, QUAL-07, QUAL-08, QUAL-09, QUAL-10, QUAL-12, QUAL-13, QUAL-14, QUAL-15, QUAL-17, QUAL-18 |
| 🟡 Corrigés, reste suivi (15) | SEC-02 → [SEC-10](#sec-10), [QUAL-02](#qual-02) · SEC-04 → [SEC-21](#sec-21), [FON-17](#fon-17) · SEC-05 → [SEC-15](#sec-15), [SEC-16](#sec-16) · SEC-07 → [SEC-14](#sec-14) · PERF-01 → [PERF-02](#perf-02) · FON-01 → [FON-11](#fon-11) · FON-02 → [FON-19](#fon-19) · FON-04 → [FON-20](#fon-20) · RGPD-01 → [RGPD-06](#rgpd-06), [RGPD-07](#rgpd-07), [RGPD-09](#rgpd-09) · QUAL-01 → [QUAL-21](#qual-21) · QUAL-03 → [QUAL-22](#qual-22) · QUAL-04 → [QUAL-20](#qual-20) · QUAL-06 → [QUAL-23](#qual-23) · QUAL-11 → [QUAL-24](#qual-24) · QUAL-19 : consigne en place, effet non mesurable sans appel réel |
| ❌ Ouverts (2) | QUAL-02 (repris ci-dessous avec une mesure), QUAL-16 |

**Réserves communes** :
- **QUAL-08 et QUAL-12** n'ont été vérifiés au navigateur que par H (Chromium) ;
- **RGPD-03** : la page affirme que les transferts sont couverts par les clauses contractuelles types. Personne n'en a trouvé la confirmation pour OpenRouter, dont l'accord de traitement n'est signé qu'avec les clients « entreprise » (H).

**Objectifs chiffrés du premier audit** (mesures de A, F et E, concordantes)

| Indicateur | Avant | Objectif | Mesuré le 10 déc. |
|---|---|---|---|
| Appels d'IA par partie | 79 | ≤ 40 | ✅ 23 à 24 |
| Jetons d'entrée par partie | ≈ 300 000 | ≤ 100 000 | ✅ ≈ 38 000 à 39 000 |
| Jetons par appel, manche 3 | 7 050 | ≤ 2 500 | ✅ 2 073 à 2 092 |
| Appels pour un débat de 180 s | 301 | ≤ 10 | ✅ 10 |
| Pire durée d'un tour d'IA | 240 s | ≤ 20 s | ✅ 20 s par appel (voir [PERF-02](#perf-02)) |
| Pire durée d'une phase de vote | 2 400 s | ≤ 120 s | ✅ 40 s |
| Bugs volontaires non détectés | 3 sur 14 | 0 | ⚠️ script de mutation interrompu sur `dev` ; 15 sur 15 tués une fois ses ancres mises à jour, mais un mutant réécrit survit ([QUAL-22](#qual-22)) |
| Avertissements `check --deploy` | 4 | 0 | ✅ 0 |

---

## 5. Points forts constatés

Les quatre audits les relèvent :
- **Correctifs prouvés** : chaque constat corrigé a son test de non-régression, et les preuves du premier audit affichent `[non reproduit]`.
- **Outillage** : CI (tests, `ruff`, migrations, `pip-audit`, fichier de versions vérifié, `gitleaks`), Dependabot, contrôles qui font échouer le build sans mentions légales ni clé d'IA.
- **Défense en profondeur sur les IA** : réponses bornées, mode JSON et validation stricte, filtre anti-fuite des loups, échéance et disjoncteur, budget par partie, coupe-circuit à chaud.
- **Cloisonnement de l'information** : aucune fuite du salon des loups ni des rôles dans le contexte envoyé aux IA (vérifié par A, H et F).
- **Sécurité web** : CSP stricte, compatible avec l'admin ; HTTPS, HSTS et cookies `Secure` hors DEBUG ; clé secrète obligatoire ; mots de passe robustes et blocage après 5 échecs.
- **RGPD** : effacement réel des parties, aucune IP en base, mentions légales complètes, fournisseurs nommés.
- **Robustesse** : une seule boucle de partie, aucun interblocage entre les verrous, diffusion de l'état sur événement.

---

## 6. Plan de remédiation

Règles du premier plan, inchangées : un commit `fix(<ID>)` par constat, avec son test et sa preuve rejouée ; une pull request par lot ; CI verte avant toute fusion.

| Lot | Constats | Effort | Fin du lot quand… |
|---|---|---|---|
| **0 — Immédiat (studio et exploitation)** | [SEC-13](#sec-13) : suspendre ou protéger le site · [SEC-16](#sec-16) : changer le mot de passe de l'admin en production · relever en production les en-têtes reçus, pour [SEC-10](#sec-10) · renseigner sur Render les variables obligatoires (`PRIVACY_CONTACT_EMAIL`, `LEGAL_PUBLISHER_ADDRESS`, `LEGAL_PUBLICATION_DIRECTOR`, `DJANGO_ADMIN_URL`, une clé d'IA) | 50 min + décisions | le site en ligne n'expose plus l'ancienne version |
| **1 — Bloquants** | [QUAL-20](#qual-20), [SEC-10](#sec-10), [QUAL-22](#qual-22) (dont la fusion de `feat/correction-alex`), [RGPD-06](#rgpd-06), [RGPD-07](#rgpd-07) | 4 h | CI verte ; preuves SEC-10 à `[non reproduit]` ; échecs attendus de P1 levés |
| **2 — Hautes et majeures** | [COUT-06](#cout-06), [QUAL-02](#qual-02), [FON-11](#fon-11), [QUAL-26](#qual-26) | 5 h 30 + décisions | budget du jour testé à horloge simulée ; preuve FON-11 à `[non reproduit]` |
| **3 — Mineures, groupées par fichier** | `agents/provider.py` : SEC-11, FON-18, FON-19, SEC-21 · `game/views.py` et accueil : SEC-12, FON-13, FON-17 · `play.js` et `play.html` : FON-16, QUAL-28 · `agents/client.py`, `game/checks.py` : COUT-07, QUAL-21, PERF-02, FON-20 · `config/` et `render.yaml` : SEC-15, SEC-18, SEC-19 · `agents/moderation.py` : SEC-14 · `game/views.py` (santé) : QUAL-24 · prompts : FON-14 · pages légales : RGPD-09, RGPD-10 | 14 h 10 | un test par constat |
| **4 — Pas urgentes** | FON-12, FON-15, FON-22, COUT-08, SEC-17, SEC-20, RGPD-08, QUAL-23, QUAL-25, QUAL-27, QUAL-29 | 4 h 55 | relecture |
| **Total** | | **≈ 29 h 25** | |

**Ordre conseillé dans le lot 1** : QUAL-20 d'abord, puisque sans CI verte les autres corrections ne sont pas vérifiées. Ensuite QUAL-22 (fusion de P1, qui apporte les tests de SEC-10), puis SEC-10.

---

## 7. Décisions attendues du studio

1. **Tout de suite** : suspendre le site ou le protéger par mot de passe jusqu'au déploiement de la version corrigée ([SEC-13](#sec-13)) ; changer le mot de passe de l'admin de production ([SEC-16](#sec-16)).
2. **Capacité** :
   - une partie à la fois assumée, ou plusieurs parties simultanées ([QUAL-02](#qual-02)) ;
   - combien de parties par jour (≈ 15 avec le quota gratuit), et faut-il une offre payante ([COUT-06](#cout-06)) ;
   - combien de parties par heure et par visiteur ([SEC-12](#sec-12)).
3. **Base de données** : offre payante, ou recréation tous les 30 jours avec export ([QUAL-26](#qual-26)).
4. **Jeu** : des nuits de durée fixe, donc un peu plus longues, pour protéger le secret de la sorcière ([FON-11](#fon-11)) ?
5. **Modération** : un vrai modèle de modération, qui ajoute un appel par message ([SEC-14](#sec-14)) ?
6. **Transparence** : quand les IA sont coupées, bandeau pendant la partie, ou refus de lancer une partie ([FON-16](#fon-16)) ?
7. **Juridique** : confirmation des clauses contractuelles types avec OpenRouter (RGPD-03) ; licence ([QUAL-16](#qual-16)).

---

## 8. Limites

- **Aucun appel réel aux modèles d'IA** dans les quatre audits, pour économiser les crédits partagés. Le comportement réel des modèles (paraphrases de [FON-19](#fon-19), [FON-14](#fon-14), consignes de QUAL-19) n'est connu que par les appels des jours 2 et 3.
- **Proxy de Render** : la position de l'adresse du client dans `X-Forwarded-For` n'est ni documentée officiellement ni mesurée. Elle conditionne la correction de [SEC-10](#sec-10).
- **Quotas des fournisseurs** : lus dans la documentation de Groq le 10 décembre (F). Les en-têtes `x-ratelimit-*` des réponses réelles font foi.
- **Navigateurs** : seul H a joué des parties au navigateur (Chromium). Firefox, Safari et les lecteurs d'écran n'ont pas été testés ([QUAL-28](#qual-28)).
- **Site en ligne** : deux requêtes de lecture, aucun test d'attaque.
- **Juridique** : regard technique, pas un avis juridique.

---

## 9. Constats détaillés

Chaque fiche donne le constat, la preuve, l'impact, la recommandation, l'estimation et ses sources. Les scripts cités sont dans `audit/preuves/` (premier audit), `audit/preuves/contre_audit/` (H), sur `feat/correction-alex` (A) et dans les preuves de E.

<a id="sec-13"></a>

### 🔴 SEC-13 — Le site en ligne tourne toujours sur la version auditée
**Catégorie** : Sécurité · Déploiement. **Sources** : F ; revérifié le 10 décembre.

**Constat.** Les correctifs sont dans le dépôt de l'équipe d'audit, pas dans le service déployé.

| Requête (10 déc.) | Attendu avec la version corrigée | Observé |
|---|---|---|
| `GET /` | `Content-Security-Policy`, HSTS, cookie CSRF `Secure` | Aucun des trois |
| `GET /healthz/` | 200 | 404 |

**Impact.** Les failles critiques du premier audit restent exploitables en ligne : partie d'un autre joueur visible (SEC-01), service bloqué par une simple requête (SEC-02), quota d'IA épuisé par une partie ordinaire (COUT-01).

**Recommandation.** Suspendre le service ou le protéger par mot de passe chez l'hébergeur dès maintenant. Déployer la version corrigée une fois [SEC-10](#sec-10) traité, puis vérifier les en-têtes et `/healthz/` en ligne.

**Estimation** : 30 min + décision.

<a id="sec-10"></a>

### 🔴 SEC-10 — Derrière le proxy, un seul visiteur bloque le jeu pour tous
**Catégorie** : Sécurité · Disponibilité. **Sources** : A, H, F, E. Régression du correctif de SEC-02.

**Constat.** `_client_ip` (`game/views.py:59-62`) lit `REMOTE_ADDR`, et `render.yaml:15` lance Daphne sans `--proxy-headers`. En production, `REMOTE_ADDR` est l'adresse du proxy pour tous les visiteurs. La limite de 3 parties par adresse et par heure devient une limite de 3 parties par heure pour tout le site.

**Preuves** (concordantes, quatre scripts différents) :
- deux Daphne locaux lancés comme sur Render (E, `sec_limite_ip_proxy.py`) : sans l'option, le 4e visiteur est refusé ;
- `sec10_limite_ip_proxy.py` (A) et `securite/sec02_ip.sh` (H) : même résultat ;
- avec `--proxy-headers`, Daphne retient la **première** adresse de `X-Forwarded-For`, que le visiteur écrit lui-même : 5 parties sur 5 en changeant d'adresse.

**Impact.** Trois parties lancées par n'importe qui, volontairement ou non, ferment le jeu à tous pendant une heure.

**Recommandation.**
1. **Mesurer en production** : journaliser une fois, pour une requête de test, `REMOTE_ADDR`, `X-Forwarded-For`, `CF-Connecting-IP` et `True-Client-IP`, avec et sans en-tête forgé.
2. Selon la mesure : lire l'adresse en comptant les proxys de confiance depuis la **droite** de `X-Forwarded-For` (nombre réglable), ou l'en-tête de la plateforme s'il n'est pas falsifiable. Jamais la première adresse.
3. Garder Daphne sans `--proxy-headers`. Lever les échecs attendus de `test_client_ip.py` (A).

**Estimation** : 1 h + la mesure.

<a id="qual-20"></a>

### 🟠 QUAL-20 — CI rouge
**Catégorie** : Qualité (intégration continue). **Sources** : A, H, F, E.

**Constat.** Depuis le 9 décembre, le job « Tests et linter » échoue (exécution `48340826201`) :
- 3 tests de `game/tests/test_providers.py` ne passent que si le `.env` local définit `OPENROUTER_MODELS`. `config/settings.py` charge le `.env` même pendant les tests, et OpenRouter n'a pas de modèle par défaut ([COUT-07](#cout-07)) ;
- `LoggingTests::test_automatic_abandon_reason_is_logged` échoue une fois sur trois à six : un humain tiré au sort et tué la première nuit laisse l'IA scriptée finir la partie avant l'abandon attendu (H, confirmé par E) ;
- `test_check_deploy_has_no_security_warning` dépend de `FAKE_AI` hérité de l'environnement (H) ;
- sur `feat/correction-alex`, 3 erreurs `ruff` dans les tests ajoutés (A).

**Impact.** Aucune pull request n'est vérifiée, et une PR a déjà été fusionnée malgré l'échec. Le résultat des tests dépend du poste.

**Recommandation.**
- Fixer `GROQ_MODELS` et `OPENROUTER_MODELS` dans les tests concernés.
- Ne pas charger le `.env` avec les réglages de test.
- Imposer le rôle de l'humain dans le test de journal.
- Corriger les 3 erreurs `ruff` de P1.
- Rendre la CI obligatoire avant toute fusion sur `dev` et `main`.

**Estimation** : 30 min.

<a id="cout-06"></a>

### 🟠 COUT-06 — Aucun budget global : ≈ 15 parties par jour avant des IA muettes
**Catégorie** : Coûts · Disponibilité. **Sources** : A, H, F (calcul de capacité). Relevé par P2 le 9 décembre.

**Constat.** Le budget de COUT-01 est **par partie** (150 000 jetons). Rien ne limite la consommation de l'ensemble des parties :

| Ressource (documentation de Groq, 10 déc.) | Quota | Parties possibles (≈ 41 000 jetons, ≈ 24 appels) |
|---|---|---|
| Groq, jetons par jour et par modèle | 200 000 × 3 modèles | ≈ 14 |
| Groq, requêtes par jour et par modèle | 1 000 × 3 | ≈ 125 |
| OpenRouter, compte gratuit | 50 requêtes par jour | ≈ 2 |

**Impact.** Une fois le quota du jour épuisé, toutes les parties se jouent avec des IA muettes et des votes au hasard jusqu'au lendemain. Le joueur voit seulement « IA injoignables ». Un seul visiteur consomme ≈ un cinquième de la capacité du jour en une heure.

**Recommandation.**
- Budget quotidien global, calculé depuis `RoundCost` ou par un compteur remis à zéro chaque jour, réglable par variable d'environnement.
- Au-delà : plus de nouvelle partie avec de vraies IA, et un message clair sur l'accueil.
- Lire les en-têtes `x-ratelimit-remaining-tokens` de Groq.
- Décision du studio sur une offre payante.

**Estimation** : 2 h + décision.

<a id="qual-02"></a>

### 🟠 QUAL-02 — Une seule partie pour tout le serveur, que deux visiteurs peuvent garder
**Catégorie** : Disponibilité · Fonctionnel. **Sources** : premier audit (🟣), A, H, F (ouvert) ; mesure de E.

**Constat.** L'état de jeu est un objet unique en mémoire (`game/session.py:649`). Pendant une partie, toute autre tentative est refusée. Une partie n'est abandonnée que si aucun onglet n'est ouvert depuis 30 s, après 3 délais manqués d'affilée, ou au-delà de 45 min. Un joueur qui répond juste avant chaque échéance de 75 s n'est jamais inactif.

**Preuve** (E, `dispo_partie_unique.py`, 45 parties jouées par le vrai moteur, joueur qui répond au dernier moment) :

| Rôle | Demandes au joueur (médiane) | Durée en production |
|---|---|---|
| Villageois | 3 | ≈ 4 min (max 14) |
| Sorcière | 7 | ≈ 9 min (max 16) |
| Loup | 10 | ≈ 12 min (max 19) |

Avec 3 parties par heure et par adresse, une adresse occupe le serveur ≈ 38 min par heure. **Deux adresses suffisent pour l'occuper en continu**, une seule tant que [SEC-10](#sec-10) n'est pas corrigé. A mesure aussi une partie médiane de 5 à 14 min (3 600 parties simulées).

**Impact.** Le site n'accueille que quelques joueurs par heure, et un visiteur malveillant le rend indisponible avec un navigateur ouvert.

**Recommandation.** Décision du studio :
1. **Une partie à la fois, assumée** : durée maximale ramenée à 20-25 min, délai humain plus court en fin de partie, file d'attente avec position et attente estimée.
2. **Plusieurs parties** : registre de parties, groupe de diffusion par partie, limite globale de parties en cours (à relier à [COUT-06](#cout-06)).

**Estimation** : option 1 : 2 h ; option 2 : 1 à 2 j.

<a id="fon-11"></a>

### 🟣 FON-11 — La nuit de la sorcière révèle ses potions restantes
**Catégorie** : Fonctionnel (fuite d'information). **Sources** : A, H, F. Reste de FON-01.

**Constat.** La phase « Nuit — la sorcière » dure le temps des appels faits à la sorcière IA, soit un appel par potion restante (`engine/night.py:196-211`). Par ailleurs, le bandeau « IA injoignables » peut changer pendant cette phase, ce qui révèle qu'une IA vient d'être appelée (A, H).

**Preuve.** `fon11_duree_phase_sorciere.py` (A) : 0,60 s, 0,30 s ou 0 s selon les potions restantes, à décisions identiques ; même mesure par H (`fon01_duree.py`). `test_a_witch_without_any_potion_is_invisible` est en échec attendu.

**Impact.** Un joueur loup sait si la sorcière vit encore et ce qu'il lui reste : c'est l'information que FON-01 a retirée du compteur. Avec de vrais modèles (1 à 20 s par appel), l'écart est net.

**Recommandation.** Durée minimale fixe pour chaque phase de nuit, même si la sorcière est morte ; `ai_down` figé la nuit, comme le compteur. Vérifier ensuite qu'une partie lente reste sous les 45 min.

**Estimation** : 1 h + décision.

<a id="rgpd-06"></a>

### 🟣 RGPD-06 — Adresse IP gardée au-delà de l'heure annoncée
**Catégorie** : RGPD (conservation). **Sources** : A, H, F ; revérifié.

**Constat.** La page de confidentialité annonce « Ton adresse IP : 1 heure en mémoire, puis oubliée ». `StartLimiter._prune(ip, now)` (`game/session.py:127-132`) ne nettoie que l'adresse qui se présente : celle d'un visiteur qui ne revient pas reste jusqu'au redémarrage. Par ailleurs, `allowed` puis `record` ne sont pas atomiques : deux lancements simultanés peuvent dépasser la limite (F).

**Preuve.** Horloge simulée : adresse toujours présente 24 h plus tard (A, F) ; `rgpd_interface/ip_retention.py` (H).

**Impact.** Information inexacte (RGPD, art. 5.1.e et 13). Volume faible, mais promesse publique.

**Recommandation.** Purger toutes les adresses expirées à chaque appel, rendre vérification et enregistrement atomiques, tester avec une horloge simulée.

**Estimation** : 30 min.

<a id="rgpd-07"></a>

### 🟣 RGPD-07 — Pseudo et adresses IP dans les journaux
**Catégorie** : RGPD (journaux, exactitude de l'information). **Sources** : A, H, F ; revérifié.

**Constat.** La page de confidentialité annonce des journaux « sans pseudo, message ni adresse IP ». C'est faux sur deux points :
- `_resolve_target` (`agents/provider.py:409`) journalise le texte de la cible écrit par l'IA, souvent le pseudo du joueur : « Cible « Camille Martin » de Amaury ramenée à l'identifiant human » (H, `log_pseudo.py`) ;
- Daphne écrit un journal d'accès avec l'adresse IP de chaque requête sur la sortie standard, donc dans les journaux de Render (`daphne/cli.py:243-251`, actif par défaut).

**Impact.** Données personnelles conservées par l'hébergeur, contrairement à l'information donnée aux joueurs.

**Recommandation.** Journaliser seulement l'identifiant retenu ; lancer Daphne avec `--access-log /dev/null`, ou corriger la page. Ajouter un test qui interdit le pseudo dans les journaux d'une partie complète.

**Estimation** : 30 min.

<a id="qual-26"></a>

### 🟣 QUAL-26 — La base gratuite expire après 30 jours, et le coupe-circuit avec elle
**Catégorie** : Exploitation. **Sources** : E.

**Constat.** `render.yaml:58-61` déclare une base PostgreSQL `plan: free`, qui « expire 30 jours après sa création ». Elle contient le suivi des coûts et **le coupe-circuit des appels IA**. Une fois la base supprimée, le coupe-circuit laisse passer les appels faute de pouvoir lire son réglage (`monitoring/killswitch.py:34-36`), et chaque appel journalise une erreur d'écriture du coût.

**Impact.** Au bout de 30 jours, l'exploitant perd son seul levier d'urgence sur la dépense d'IA. La procédure d'export (`docs/exploitation.md`) existe, mais rien ne la rappelle.

**Recommandation.** Coupe-circuit pilotable aussi par une variable d'environnement (`AI_CALLS_ENABLED=0`), lisible sans base ; rappel calendrier à J+25 ; décision de budget (base payante).

**Estimation** : 30 min + décision.

<a id="sec-11"></a>

### 🔵 SEC-11 — Le pseudo sert de modèle de remplacement dans `re.sub`
**Sources** : A, F ; revérifié (`agents/provider.py:378`).

Un `\` dans le pseudo fait jeter toutes les réponses des IA (13 sur 13, `sec11_pseudo_antislash.py`), et `\g<0>` fait apparaître « human ». L'accueil refuse ces pseudos depuis SEC-04 : le défaut n'est plus atteignable, mais il reviendrait au moindre assouplissement de la liste blanche ([FON-17](#fon-17)). **Recommandation** : `re.sub(motif, lambda m: pseudo, message)`, puis lever les 11 échecs attendus de `test_hostile_pseudos.py`. **Estimation** : 15 min.

<a id="sec-12"></a>

### 🔵 SEC-12 — 3 parties par heure et par adresse, c'est peu
**Sources** : A, F.

Une partie médiane dure de 5 à 14 min : un joueur motivé atteint la limite en moins d'une heure, et une famille ou une classe derrière la même box la partage. Le point reste vrai une fois [SEC-10](#sec-10) corrigé, et `MAX_GAMES_PER_IP_PER_HOUR` n'est pas réglable par variable d'environnement. **Recommandation** : limite fixée par le studio, en cohérence avec [COUT-06](#cout-06) (un budget global protège mieux le quota qu'une limite par adresse très basse), et réglable. **Estimation** : 15 min + décision.

<a id="sec-14"></a>

### 🔵 SEC-14 — Trous du filtre de modération
**Sources** : H, F, E.

`agents/moderation.py` compare une liste de mots après normalisation de la casse, des accents et des espaces. Il laisse passer :

| Message | Bloqué |
|---|---|
| « sale arabe », « Heil Hitler » | oui |
| « s4le arabe », « sale arab3 », « s a l e a r a b e », « sale_arabe », « sale.arabe », espace invisible | non |
| insultes sexistes (« salope », « grosse pute ») | non |
| incitation au suicide (« va te pendre », « suicide-toi ») | non |

Le risque principal vient des **réponses des IA**, générées par des modèles gratuits et affichées à un public de 15 ans et plus. Les mentions légales annoncent pourtant que les propos haineux sont refusés automatiquement. **Recommandation** : normaliser chiffres, séparateurs et caractères invisibles ; élargir la liste ; évaluer un modèle de modération chez Groq (Llama Guard), appliqué d'abord aux réponses des IA. **Estimation** : 1 h 30.

<a id="sec-15"></a>

### 🔵 SEC-15 — L'admin peut être bloquée à distance
**Sources** : H, E ; revérifié (`AXES_LOCKOUT_PARAMETERS = ["username"]`).

Le blocage après 5 échecs se fait par identifiant seul, un choix justifié tant que l'adresse IP n'est pas fiable. Mais 5 mauvais mots de passe sur `admin` donnent `[200, 200, 200, 200, 429]`, puis le **bon** mot de passe est refusé pendant une heure (H, `sec05_variantes.py`). **Recommandation** : identifiant d'admin non trivial (refusé par `ensure_admin`) ; combiner identifiant et adresse une fois [SEC-10](#sec-10) corrigé, ou délai progressif ; documenter `axes_reset_username`. **Estimation** : 30 min.

<a id="sec-16"></a>

### 🔵 SEC-16 — Un compte admin créé avant le correctif n'est jamais revérifié
**Sources** : H.

`ensure_admin` (`monitoring/management/commands/ensure_admin.py:27-29`) ne modifie jamais un compte existant. Le compte de production, créé avant SEC-05, garde son ancien mot de passe : « admin ouvert avec le mot de passe « 1 » après un build réussi : True » (`sec05_compte_existant.py`). `docs/exploitation.md` affirme à tort qu'un mot de passe faible fait échouer le build. **Recommandation** : **changer le mot de passe de l'admin de production** ; faire échouer `ensure_admin` si le mot de passe configuré ne passe pas les validateurs ; corriger la documentation. **Estimation** : 20 min.

<a id="sec-18"></a>

### 🔵 SEC-18 — Adresse d'admin par défaut acceptée au build
**Sources** : A, E.

Le contrôle de l'adresse `/admin/` est un **avertissement** (`config/checks.py:13-16`). Le build lance `check --deploy --fail-level ERROR`, qui ne s'arrête que sur les erreurs : sans `DJANGO_ADMIN_URL`, l'admin est publié à l'adresse visée par tous les robots (vérifié par E : code de sortie 0). **Recommandation** : erreur hors DEBUG, comme les mentions légales et les clés d'IA. **Estimation** : 15 min.

<a id="sec-19"></a>

### 🔵 SEC-19 — Exécutable Tailwind téléchargé sans version figée
**Sources** : E.

Sans `TAILWIND_CLI_VERSION`, `tailwind build` télécharge la **dernière** version publiée et l'exécute à chaque déploiement, sans vérification d'empreinte. Les dépendances Python, elles, sont figées avec empreintes. **Recommandation** : version figée (4.3.5, celle utilisée aujourd'hui) et vérification de l'empreinte SHA-256 publiée par Tailwind avant le build. **Estimation** : 15 min.

<a id="sec-21"></a>

### 🔵 SEC-21 — Variantes de « Narrateur » acceptées comme pseudo
**Sources** : H. Reste de SEC-04.

Les 6 contournements d'origine sont refusés, mais `Le Narrateur`, `Narratrice`, `Maître du jeu`, `MJ` et `humain` sont acceptés. Le préfixe qui distingue l'auteur humain dans le prompt (point 4 de la recommandation de SEC-04) n'a pas été fait. **Recommandation** : compléter la liste des noms réservés ; préfixer les messages du joueur dans le prompt. **Estimation** : 45 min.

<a id="fon-13"></a>

### 🔵 FON-13 — Partie coupée : retour à l'accueil sans explication
**Sources** : A, F.

`play.js` renvoie à l'accueil sans message quand la connexion est fermée (code 4403) ou que l'état n'est plus actif. C'est le cas d'une partie abandonnée pour inactivité, pour durée maximale, ou effacée 10 min après la fin : l'écran de fin disparaît alors de lui-même. **Recommandation** : transmettre la raison (`{"active": false, "reason": …}` ou code de fermeture) et l'afficher sur l'accueil par un `?erreur=`. **Estimation** : 45 min.

<a id="fon-14"></a>

### 🔵 FON-14 — Les IA savent qui est l'humain, et le disent
**Sources** : A, H, F, E. Observé en jeu réel par P2.

Le prompt système présente « un joueur humain et d'autres agents IA » (`agents/prompts.py:52`), et chaque prompt liste « human (Camille), ia_1 (Ines)… » (`engine/roster.py:41-42`). En jeu réel, une IA a écrit : « Camille, tu es le seul humain : as-tu une piste à partager ? ». Ce n'est pas une fuite, puisque le joueur sait qu'il joue contre des IA, mais l'humain est mis à part et peut être ciblé pour cette raison. **Recommandation** : identifiants neutres et mélangés (`j1` à `j6`), retraduits à la réception ; consigne de ne pas parler de la nature des joueurs, en gardant celle de l'AI Act (reconnaître être une IA si on le demande sincèrement) ; test qui interdit « human » et « humain » dans les prompts. **Estimation** : 1 h 30.

<a id="fon-16"></a>

### 🔵 FON-16 — Coupe-circuit : IA scriptée sans prévenir le joueur
**Sources** : H, F, E.

Quand l'exploitant coupe les appels, `KillSwitchProvider` (`game/providers.py:390-401`) répond avec l'IA scriptée : 5 phrases fixes, votes au hasard, sans la mention « (vote par défaut) ». Le badge affiche encore le dernier modèle appelé, et la page de confidentialité affirme que les messages sont générés par des modèles de langage. **Recommandation** : indicateur dans l'état diffusé, bandeau « IA indisponibles : personnages scriptés », badge adapté ; ou refus de lancer une partie (décision du studio). **Estimation** : 30 min.

<a id="fon-17"></a>

### 🔵 FON-17 — Pseudos légitimes refusés
**Sources** : F. Effet de bord de SEC-04.

La liste blanche `[A-Za-zÀ-ÖØ-öø-ÿ0-9' -]` refuse `O’Neil` (apostrophe typographique insérée par les claviers iOS et macOS), `Œdipe`, `Łukasz` et le tiret insécable. Le message affiché dit pourtant que les apostrophes et les tirets sont autorisés. **Recommandation** : normaliser `’` en `'` et les tirets typographiques en `-` ; ajouter `Œœ` et le bloc latin étendu A, en gardant la comparaison par squelette (SEC-04) et après [SEC-11](#sec-11). **Estimation** : 20 min.

<a id="fon-18"></a>

### 🔵 FON-18 — La relance anti-fuite fait perdre des votes valides
**Sources** : H.

Au vote, un loup IA qui vote correctement mais écrit un message jugé révélateur est relancé, alors que les messages de vote ne sont jamais publiés (`agents/provider.py:71`, `:418-429`). Si la relance échoue, le vote valide est remplacé par un vote d'office, et chaque relance repart avec un délai de 20 s (`wolf_retry_vote.py`). **Recommandation** : filtrer pendant le débat seulement ; en cas d'échec de la relance, garder l'action avec `message=None`. **Estimation** : 15 min.

<a id="fon-19"></a>

### 🔵 FON-19 — Le filtre anti-fuite des loups laisse passer les paraphrases
**Sources** : H. Reste de FON-02.

Le salon des loups n'est plus envoyé aux IA le jour, mais le prompt de jour rappelle « Tes alliés loups : … », et le filtre de sortie laisse passer 11 paraphrases sur 13 (« Baptiste est aussi un loup-garou »). Mesuré avec de faux clients seulement : la fréquence réelle est inconnue. **Recommandation** : ne plus rappeler les alliés le jour, ou détecter toute mention d'un allié avec un terme de rôle. **Estimation** : 45 min.

<a id="fon-20"></a>

### 🔵 FON-20 — Un tour d'IA commencé en fin de débat le dépasse
**Sources** : A, H. Reste de FON-04.

Le tour de l'humain est borné par le temps restant, pas celui d'une IA : un débat de 180 s peut en durer 199 (A), et un débat annoncé à 2,5 s en dure 4 (H). **Recommandation** : passer le temps restant comme échéance du tour d'IA. **Estimation** : 30 min.

<a id="perf-02"></a>

### 🔵 PERF-02 — L'échéance de 20 s porte sur chaque appel, pas sur le tour
**Sources** : H. Reste de PERF-01.

Avec la relance, un vote d'IA peut prendre 39 s, et 78 s par loup dans le pire cas. Un serveur qui répond goutte à goutte tient 40 s, car le délai de `requests` porte sur chaque lecture. **Recommandation** : échéance globale par tour, appliquée aussi à la lecture complète de la réponse. **Estimation** : 1 h.

<a id="cout-07"></a>

### 🔵 COUT-07 — Clé OpenRouter sans liste de modèles : repli inutilisable, message faux
**Sources** : H, F.

`GroqClient` a des modèles par défaut, `OpenRouterClient` aucun (`agents/client.py:283-288`). Avec une clé OpenRouter mais sans `OPENROUTER_MODELS`, OpenRouter est écarté sans rien dire, et `game.E002` affirme que « les clés sont vides ». C'est aussi la cause technique de [QUAL-20](#qual-20). **Recommandation** : les modèles de `render.yaml` comme valeurs par défaut ; nommer la variable qui manque vraiment dans `W001` et `E002`. **Estimation** : 20 min.

<a id="qual-21"></a>

### 🔵 QUAL-21 — L'échec d'un fournisseur d'IA ne laisse aucune trace
**Sources** : A, H ; arbitrage de la section 3.2.

Quand un fournisseur échoue et que l'autre prend le relais, rien n'est journalisé : clé Groq refusée (401), OpenRouter répond, journal vide (A). Ni statut HTTP, ni cause, ni durée. Le projet n'a pas non plus de configuration `LOGGING` propre : le format et le niveau dépendent de Daphne. **Correction d'un constat de F et E** : en production, les messages INFO sortent bien, car Daphne configure la journalisation au niveau INFO. **Recommandation** : journaliser chaque échec de fournisseur (statut, type d'erreur, durée, sans contenu) ; une configuration `LOGGING` explicite, pour ne plus dépendre de Daphne. **Estimation** : 45 min.

<a id="qual-22"></a>

### 🔵 QUAL-22 — Preuves et tests de vérification à remettre à jour
**Sources** : A, H, F, E.

1. `qual03_tests_mutation.py` s'interrompt sur M04 sur `dev`. Ses ancres M04 et M14 sont mises à jour par `01a09be` (branche `feat/p4-securite-outillage`, pas encore fusionnée) : 15 mutants sur 15 tués. Il ne vérifie pas que la suite passe **sans** mutant, copie le `.env` et ne nettoie pas en cas d'échec (H).
2. Le mutant M04' (salon des loups transmis à un non-loup la nuit) survit : aucun test ne le détecte, même si le défaut est sans effet aujourd'hui (F, A).
3. Mesures « par partie » de COUT-01 et COUT-03 fausses dans `SUIVI_CORRECTIFS_P2.md` : elles ont été faites avec un script de mesure cassé. La mesure juste est de 39 216 jetons d'entrée et 24 appels (F).
4. `fon01_compteur_nuit.py` affiche « FAILLE CONFIRMÉE » même FON-01 corrigé, et `sec11_pseudo_antislash.py` affiche « accepté à l'accueil : True » d'après l'ancienne règle (A, F).
5. Le travail de P1 n'est pas fusionné : 3 preuves et 5 fichiers de tests sur `feat/correction-alex`.

**Recommandation** : fusionner `feat/correction-alex` puis `01a09be` ; ajouter le test qui tue M04' ; corriger les deux preuves trompeuses et les mesures du suivi P2 ; ajouter les preuves de P1 et la campagne de mutation à `run_all.sh`. **Estimation** : 1 h 30.

<a id="qual-24"></a>

### 🔵 QUAL-24 — `/healthz/` ne voit pas un thread de jeu bloqué
**Sources** : H ; arbitrage de la section 3.2.

`/healthz/` détecte un thread de jeu **mort** (`game/views.py:153-155`), mais un thread **bloqué** répond `200 {"partie_en_cours": true, "problemes": []}` (`qual11_thread_bloque.py`). `docs/exploitation.md` promet un 503 dans ce cas. **Recommandation** : horodater la dernière progression de la partie et répondre 503 si elle est trop ancienne ; corriger la documentation. **Estimation** : 1 h.

<a id="qual-28"></a>

### 🔵 QUAL-28 — Fils de discussion relus en entier par les lecteurs d'écran (à vérifier)
**Sources** : E ; signalé en limite par F.

Le salon du village et celui des loups sont des zones `aria-live="polite"` (`play.html:54`, `:59`), vidées et reconstruites à chaque nouveau message (`play.js:55`, `replaceChildren`). Avec la plupart des lecteurs d'écran, chaque nouveau message ferait relire tout le fil. Constat issu de la lecture du code, non testé avec un lecteur d'écran. **Recommandation** : n'ajouter que les nouveaux messages, puis vérifier avec NVDA ou VoiceOver. **Estimation** : 1 h 30.

<a id="rgpd-09"></a>

### 🔵 RGPD-09 — Autres écarts de la page de confidentialité
**Sources** : H.

- « La base de données garde seulement des compteurs de coût » est faux : la table `axes_accessattempt` garde l'identifiant saisi, le navigateur et l'heure de chaque échec de connexion à l'admin, jusqu'au prochain échec.
- La liste des données envoyées aux fournisseurs d'IA est incomplète : y manquent les votes du joueur, ses propositions de victime s'il est loup, et la cible transmise à la sorcière IA.
- Le « début » de partie annoncé dans les journaux n'est jamais journalisé.

**Recommandation** : déclarer et purger les tentatives de connexion ; compléter la liste ; aligner la phrase sur les journaux réels ([RGPD-07](#rgpd-07)). **Estimation** : 30 min.

<a id="rgpd-10"></a>

### 🔵 RGPD-10 — Les mentions légales promettent une action impossible
**Sources** : H, F, E.

Les règles d'usage affirment que « l'éditeur peut interrompre une partie qui ne respecte pas ces règles » (`legal.html:39`). Aucun outil ne le permet : l'admin ne donne accès qu'aux compteurs de coût et au coupe-circuit. **Recommandation** : une action d'admin « arrêter la partie en cours », qui réutilise l'abandon existant et efface les données ; sinon, retirer la phrase. **Estimation** : 45 min.

<a id="fon-12"></a>

### ⚪ FON-12 — Personnalités rédigées au masculin, aussi pour les IA féminines
**Sources** : A, H, F (10 combinaisons sur 10).

« charmant, chaleureux », « stratège froid », « Anxieux » sont envoyés tels quels à Ines et Sarah. Reste aussi « ton allié loup » dans l'avertissement de jour quand l'allié est mort (`agents/provider.py:281`, H). **Recommandation** : rédaction épicène, test sur chaque prénom féminin. **Estimation** : 30 min.

<a id="fon-15"></a>

### ⚪ FON-15 — Libellés de phase et de fin incohérents
**Sources** : H, F.

À deux joueurs, l'écran affiche « Nuit — la sorcière » pendant le jour sans vote (`engine/engine.py:113-122`) ; « Jour — vote · tour N+1 » pendant « La nuit tombe » ; « tour » désigne à la fois la manche et le tour de parole ; titre de fin « Le Village gagnent ! » (`play.js:239`). **Recommandation** : passer en phase de jour avant l'annonce, corriger les libellés, test. **Estimation** : 25 min.

<a id="fon-22"></a>

### ⚪ FON-22 — Analyse des réponses d'IA à resserrer
**Sources** : H.

Un objet JSON *cité* dans le texte est pris pour la réponse (`agents/schema.py:96-110`) ; un message coupé à 500 caractères peut en faire 660 une fois les identifiants remplacés par les pseudos. **Recommandation** : préférer le dernier objet JSON complet, couper après le remplacement. **Estimation** : 40 min.

<a id="cout-08"></a>

### ⚪ COUT-08 — Budget de jetons contourné par une réponse sans `usage`
**Sources** : H.

Une réponse sans champ `usage`, ou avec un `usage` non entier, n'est pas comptée. Impact limité par le plafond de tours (37 appels au pire). **Recommandation** : estimer les jetons d'après la longueur du prompt et de la réponse quand `usage` manque. **Estimation** : 30 min.

<a id="sec-17"></a>

### ⚪ SEC-17 — Clé secrète triviale acceptée hors DEBUG
**Sources** : H ; revérifié.

`DJANGO_SECRET_KEY=" "` ou `"a"` passe : `if not SECRET_KEY` (`config/settings.py:23`) n'arrête que la valeur vide, et l'avertissement `security.W009` ne bloque pas le build. **Recommandation** : refuser une clé de moins de 50 caractères hors DEBUG. **Estimation** : 10 min.

<a id="sec-20"></a>

### ⚪ SEC-20 — Veille des dépendances et des outils incomplète
**Sources** : H, E.

`pip-audit` ne tourne que sur les pushs et les PR, sans exécution planifiée ; `pytest`, `ruff` et `pip-audit` ne sont pas figés en CI ; les actions GitHub utilisées sont signalées en fin de vie (Node.js 20 : `actions/checkout@v4`, `actions/setup-python@v5`, `gitleaks-action@v2`), même si elles tournaient encore le 9 décembre. **Recommandation** : exécution planifiée hebdomadaire, outils figés, actions à jour (Dependabot les proposera). **Estimation** : 40 min.

<a id="rgpd-08"></a>

### ⚪ RGPD-08 — Stockage de session du navigateur non mentionné
**Sources** : F.

`play.js` garde dans le `sessionStorage` que le joueur a refermé le bandeau de budget. Ce stockage est strictement nécessaire, mais la page annonce « seuls deux cookies techniques ». **Recommandation** : une ligne dans la section cookies (clé, finalité, durée). **Estimation** : 10 min.

<a id="qual-23"></a>

### ⚪ QUAL-23 — Documentation en décalage avec le code
**Sources** : A, H, F.

Le README annonce 259 tests (896), l'admin sur `/admin/`, une victoire « quand un camp est éliminé » contraire à la règle validée, et omet les variables obligatoires des mentions légales et `MINIMUM_AGE`. `MAX_GAME_DURATION_S`, `MAX_HUMAN_TIMEOUTS`, `GAME_RETENTION_S` et `MAX_GAMES_PER_IP_PER_HOUR` sont présentés comme réglables, mais aucune variable d'environnement ne les lit. La ligne 5 de `REPARTITION_TACHES.md` annonce 3 constats ajoutés au rapport, qui en ont été retirés (A). **Recommandation** : mettre à jour le README et `.env.example` ; lire ces réglages avec `env_int`. **Estimation** : 30 min.

<a id="qual-25"></a>

### ⚪ QUAL-25 — Pages d'erreur 400 et 403 de Django
**Sources** : H.

Les pages 400 et 403 (CSRF) restent celles de Django : leur style en ligne est bloqué par la CSP, et elles n'ont pas de favicon. Le bandeau IA de `/jouer/` est hors des zones repères (axe-core, règle « region »). **Recommandation** : gabarits `400.html` et `403_csrf.html` du jeu ; bandeau dans une zone repère. **Estimation** : 20 min.

<a id="qual-27"></a>

### ⚪ QUAL-27 — Une variable de durée mal saisie empêche le démarrage
**Sources** : E.

`HUMAN_TIMEOUT_S`, `DEBATE_DURATION_S`, `IDLE_ABANDON_S` et `PHASE_PAUSE_S` sont convertis directement par `int()` ou `float()` (`config/settings.py:183-190`) : `HUMAN_TIMEOUT_S=75s` fait planter le démarrage. La fonction tolérante `env_int` existe déjà pour `AI_TOKEN_BUDGET`. **Recommandation** : l'utiliser partout, avec une version décimale. **Estimation** : 15 min.

<a id="qual-29"></a>

### ⚪ QUAL-29 — Petites incohérences de code
**Sources** : H, E.

- `_report_usage` et `_report_call` (`agents/client.py:189`, `:200`) avalent toute exception sans trace.
- `logger` est déclaré deux fois dans `agents/provider.py` (lignes 30 et 33).
- Identifiant de partie parfois faux dans le journal d'erreur (`game/session.py:457`), et course minime sur les compteurs d'IA entre deux parties (`game/session.py:224`, `stats_race.py`).

**Recommandation** : un avertissement dans les journaux plutôt que `pass` ; supprimer le doublon ; capturer l'identifiant au lancement du thread. **Estimation** : 45 min.

<a id="qual-16"></a>

### ⚪ QUAL-16 — Pas de licence
**Sources** : premier audit ; A, H, F, E.

Aucun fichier `LICENSE` : par défaut, personne n'a le droit de réutiliser le code. **Recommandation** : décision du studio avant la publication du dépôt.
