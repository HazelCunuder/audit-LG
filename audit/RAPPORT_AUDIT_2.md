# Rapport d'audit n° 2 — Loup-Garou solo contre des agents IA

| | |
|---|---|
| **Client** | Studio Lanterne |
| **Dépôt audité** | `HazelCunuder/audit-LG`, branche `dev`, commit `3178845` (9 déc. 2026) |
| **Date** | 10 décembre 2026 |
| **Périmètre** | Sécurité, RGPD, AI Act, fonctionnel, qualité du code, exploitation, coûts et performances |
| **Méthode** | Audit complet du code tel qu'il est aujourd'hui, mené sans s'appuyer sur les audits précédents |
| **Preuves** | `preuves/` : scripts reproductibles (`scripts/`) et sorties de référence (`sorties/`) |

---

## 1. Résumé d'audit

**Peut-on mettre le jeu en ligne en l'état ? Non, pas avant deux corrections courtes.**

Le jeu est de bonne qualité :
- le moteur applique les règles et valide toute proposition d'une IA ;
- les informations secrètes sont cloisonnées ;
- les protections web sont en place (HTTPS, CSP stricte, CSRF, droits vérifiés à chaque message WebSocket) ;
- les coûts d'IA sont maîtrisés : environ 23 appels par partie, budget de jetons, délais bornés ;
- 896 tests passent, avec 97 % de couverture ;
- aucune donnée personnelle n'est écrite en base.

Deux problèmes empêchent pourtant une ouverture au public :

1. **Derrière le proxy de l'hébergeur, le site ne peut accueillir que 3 parties par heure pour tout le monde** ([SEC-01](#sec-01)). La limite de 3 parties par adresse IP lit l'adresse du proxy et non celle du joueur : à partir de la 4e partie dans l'heure, tous les visiteurs sont refusés avec un message qui leur reproche « trop de parties lancées depuis ta connexion ». Si l'option `--proxy-headers` de Daphne est ajoutée pour corriger cela, un en-tête falsifié suffit alors à contourner la limite. Les deux comportements sont reproduits avec un vrai serveur.
2. **Le serveur n'accueille qu'une partie à la fois, et un seul visiteur peut la garder** ([FON-01](#fon-01)). Pendant une partie, tous les autres visiteurs sont refusés. En répondant lentement mais sans dépasser les délais, un joueur garde le serveur de 4 à 19 minutes par partie selon le rôle choisi. Deux adresses IP suffisent pour l'occuper en continu, et le contournement de SEC-01 réduit ce besoin à une seule.

**Recommandation immédiate** : corriger [SEC-01](#sec-01) (≈ 1 h) avant toute ouverture publique. Pour [FON-01](#fon-01), le studio doit trancher entre deux voies :
- accepter une partie à la fois, avec une file d'attente et une durée maximale plus courte ;
- ouvrir le chantier multi-parties.

S'y ajoute un problème **majeur** d'exploitation : la base de données gratuite expire après 30 jours, et avec elle le coupe-circuit des IA. Il reste aussi des points mineurs :
- la CI est rouge ;
- les journaux d'information sont perdus ;
- les IA savent quel joueur est l'humain ;
- le filtre de modération se contourne facilement ;
- les mentions légales promettent une action impossible.

### Échelle de gravité (5 niveaux)

| Niveau | Définition | Quand corriger |
|---|---|---|
| 🔴 **Critique** | Exploitable aujourd'hui sans compétence particulière ; atteint d'autres joueurs ou la disponibilité du service pour tous | Immédiatement, avant toute mise en ligne |
| 🟠 **Haute** | Risque réel et prouvé (non-conformité légale, fuite d'information de jeu, coût ou blocage du service), sans condition particulière | Avant la publication |
| 🟣 **Majeure** | Défaut réel, mais dont l'exploitation demande une condition particulière (mauvaise configuration, délai, abus volontaire) ou dont l'impact est limité | Avant ou juste après la publication |
| 🔵 **Mineure** | Robustesse, confort de jeu, qualité ou dette technique, à faible impact | À planifier |
| ⚪ **Pas urgente** | Amélioration ou hygiène sans impact actuel, utile pour l'évolution du projet | Quand le temps le permet |

### Chiffres clés

| Niveau | Nombre | Effort estimé |
|---|---|---|
| 🔴 Critique | 1 | 1 h |
| 🟠 Haute | 1 | 2 h (file d'attente) ou 1 à 2 j (multi-parties) + décision |
| 🟣 Majeure | 1 | 30 min + décision de budget |
| 🔵 Mineure | 9 | 7 h 30 |
| ⚪ Pas urgente | 4 | 1 h 10 + une décision sur la licence |
| **Total** | **16** | **≈ 12 h 10** (hors multi-parties) |

<a id="synthese"></a>

### Tableau de synthèse

Cliquer sur un identifiant ouvre la fiche détaillée du constat (section 8).

| ID | Niveau | Catégorie | Constat | Recommandation | Estimation |
|---|---|---|---|---|---|
| **[SEC-01](#sec-01)** | 🔴 Critique | Sécurité · Disponibilité | Derrière le proxy, la limite par IP ferme le site à tous après 3 parties par heure ; la correction évidente (`--proxy-headers`) la rend contournable | Lire l'adresse ajoutée par le proxy (dernière entrée de `X-Forwarded-For`), test avec en-tête falsifié, vérification sur l'hébergeur | 1 h |
| **[FON-01](#fon-01)** | 🟠 Haute | Disponibilité · Fonctionnel | Une seule partie pour tout le serveur : un visiteur bloque tous les autres, 2 adresses IP suffisent à l'occuper en continu | Décision du studio : file d'attente, durée maximale plus courte et affichage de l'attente ; ou plusieurs parties simultanées | 2 h ou 1 à 2 j |
| **[QUAL-04](#qual-04)** | 🟣 Majeure | Exploitation | La base gratuite expire après 30 jours : suivi des coûts perdu, coupe-circuit IA inopérant, builds suivants probablement en échec | Base payante, ou export et recréation planifiés ; coupe-circuit lisible sans base (variable d'environnement) | 30 min + décision |
| **[QUAL-01](#qual-01)** | 🔵 Mineure | Qualité (tests, CI) | CI rouge : 3 tests ne passent qu'avec le `.env` du poste ; la campagne de mutation du dépôt ne s'exécute plus | Fixer les variables dans les tests, isoler les tests du `.env`, CI obligatoire avant fusion | 30 min |
| **[QUAL-02](#qual-02)** | 🔵 Mineure | Exploitation (journaux) | Aucune configuration `LOGGING` : les événements de niveau INFO (début, fin, abandon de partie) sont perdus | Configurer `LOGGING` (format horodaté, niveau INFO pour `game`, `agents`, `monitoring`) | 30 min |
| **[FON-02](#fon-02)** | 🔵 Mineure | Fonctionnel (prompts) | Chaque IA sait qu'un seul joueur est humain et lequel (identifiant `human`) | Identifiants neutres et mélangés dans les prompts ; ne plus annoncer « un joueur humain » ; test | 1 h 30 |
| **[SEC-02](#sec-02)** | 🔵 Mineure | Sécurité (configuration) | Sans `DJANGO_ADMIN_URL`, l'admin est publié sur `/admin/` et le build passe | Passer le contrôle en erreur hors DEBUG | 15 min |
| **[SEC-03](#sec-03)** | 🔵 Mineure | Sécurité (chaîne d'approvisionnement) | Chaque build télécharge la dernière version de l'exécutable Tailwind, sans version figée ni empreinte | Figer `TAILWIND_CLI_VERSION`, ou committer le CSS compilé | 15 min |
| **[SEC-04](#sec-04)** | 🔵 Mineure | Sécurité · Conformité | Filtre de modération par mots-clés, contourné par un chiffre, des espaces ou un séparateur | Modèle de modération chez un fournisseur déjà utilisé, surtout pour les réponses des IA ; à défaut, normalisation renforcée | 1 h 30 |
| **[IA-01](#ia-01)** | 🔵 Mineure | AI Act · Transparence | Coupe-circuit activé : les IA sont remplacées par des phrases préécrites sans que le joueur le sache | Bandeau dédié et badge « IA scriptée » ; ou refus de lancer une partie | 45 min |
| **[RGPD-01](#rgpd-01)** | 🔵 Mineure | Juridique (information) | Les mentions légales affirment que l'éditeur peut interrompre une partie ; aucun outil ne le permet | Action « arrêter la partie en cours » dans l'admin, ou retrait de la phrase | 45 min |
| **[QUAL-03](#qual-03)** | 🔵 Mineure | Accessibilité | Fils de discussion en `aria-live` entièrement reconstruits à chaque message : risque de relecture complète par les lecteurs d'écran | Ajouter seulement les nouveaux messages ; test avec un lecteur d'écran | 1 h 30 |
| **[QUAL-05](#qual-05)** | ⚪ Pas urgente | Robustesse (configuration) | Une faute de frappe dans 4 variables de durée empêche le site de démarrer | Utiliser la lecture tolérante déjà présente (`env_int`) | 15 min |
| **[SEC-05](#sec-05)** | ⚪ Pas urgente | Sécurité (durcissement) | Blocage de l'admin par identifiant (un tiers peut bloquer l'admin légitime) ; HSTS d'une heure seulement | Identifiant d'admin non trivial ; HSTS à 1 an après validation | 15 min |
| **[QUAL-06](#qual-06)** | ⚪ Pas urgente | Juridique | Pas de fichier `LICENSE` | Choisir une licence (décision du studio) | décision |
| **[QUAL-07](#qual-07)** | ⚪ Pas urgente | Qualité | Petites incohérences : échecs du suivi des coûts silencieux, `logger` déclaré deux fois, actions GitHub en fin de vie | Corrections ponctuelles | 40 min |

---

## 2. Méthode

1. **Lecture intégrale** du code applicatif (moteur, agents, interface, session de jeu, suivi des coûts, configuration, gabarits, JavaScript), de la configuration de déploiement, de la CI et de la documentation.
2. **Outils** :
   - `pytest` avec mesure de couverture ;
   - `ruff`, `bandit` ;
   - `manage.py check --deploy` avec des réglages de production ;
   - `pip-audit` sur le fichier de versions figées ;
   - recherche de clés d'API dans tout l'historique git (207 commits) ;
   - campagne de mutation et outils de mesure du dépôt ;
   - lecture des exécutions de la CI GitHub.
3. **Preuve par reproduction** : chaque constat est démontré par un script qui pilote le vrai code (IA scriptée, serveur Daphne local, base jetable), sans clé API, ou par un extrait de code cité avec sa ligne. Les scripts et leurs sorties sont dans `preuves/` (section 7).
4. **Gravité** : elle combine l'impact (combien de joueurs, quelle donnée), la facilité d'exploitation et les protections réellement en place. Elle est exprimée sur l'échelle à 5 niveaux de la section 1.
5. **Estimation** : l'effort indiqué comprend la correction **et** son test de non-régression, pour un·e développeur·se qui connaît Django.

### Résultats des contrôles automatiques

| Contrôle | Résultat |
|---|---|
| `pytest` (toutes les suites, un seul lanceur) | ✅ 896 tests réussis en local ; ⚠️ 3 échecs en CI ([QUAL-01](#qual-01)) |
| Couverture | ✅ 97 % (lignes et branches, hors tests et migrations) |
| Tests d'invariants | ✅ 300 parties aléatoires vérifiées après chaque nuit et chaque jour |
| Campagne de mutation (15 bugs volontaires) | ⚠️ Le script du dépôt s'arrête au 4e mutant (ancres périmées). Avec deux ancres corrigées : ✅ 15 sur 15 détectés |
| `ruff` | ✅ Aucune remarque |
| `manage.py check --deploy` | ✅ Aucun problème (2 contrôles neutralisés et justifiés en commentaire) ; ⚠️ l'adresse d'admin par défaut n'y est qu'un avertissement ([SEC-02](#sec-02)) |
| `pip-audit` (`requirements.lock`, versions et empreintes) | ✅ Aucune vulnérabilité connue (10 déc. 2026) |
| `bandit` | ✅ Aucun problème réel. Il signale `random` (utilisé pour le jeu, pas pour la sécurité), la clé de développement (refusée hors DEBUG) et 2 `try/except/pass` ([QUAL-07](#qual-07)) |
| Secrets dans l'historique git | ✅ Aucune clé API ni mot de passe |
| SQL brut, `eval`, `mark_safe`, `|safe`, `innerHTML` | ✅ Aucun : ORM Django et `textContent` uniquement |
| Intégration continue GitHub | ⚠️ Active (tests, `ruff`, migrations, `pip-audit`, `gitleaks`) mais **rouge** depuis le 9 déc. ([QUAL-01](#qual-01)) |

---

## 3. Tests réels avec les LLM

**Aucun appel aux vrais modèles n'a été fait dans cet audit.** Les clés d'API sont partagées par l'équipe et leur quota est limité. Tout a été mesuré avec l'IA scriptée du projet et les vrais prompts, sans réseau.

**Conséquence.** Trois questions restent ouvertes :
- la fréquence réelle des écarts des modèles (fuites, réponses mal formées) ;
- le fonctionnement du fournisseur de secours ([section 6](#limites)) ;
- l'effet réel de [FON-02](#fon-02) sur les votes.

Il est recommandé de jouer **une dizaine de parties réelles** avant la publication, avec le suivi des coûts activé.

---

## 4. Points forts constatés

- **« L'IA propose, le moteur valide »** : toute mort, potion, vote ou victoire passe par `engine/actions.py`. Une proposition d'IA invalide est ignorée ou relancée une fois avec la raison du refus, et le moteur a un repli pour chaque cas.
- **Cloisonnement de l'information** :
  - le contexte de chaque IA est construit à un seul endroit (`engine/context.py`) ;
  - seuls les loups voient leur salon, et seulement pendant leur nuit ;
  - seule la sorcière voit la cible des loups ;
  - le compteur de jetons affiché au joueur ne trahit pas l'activité de nuit ;
  - le joueur ne reçoit jamais le rôle d'un vivant, sauf ses alliés loups.
- **Anti-injection** : les messages sont balisés et échappés avant d'être envoyés aux IA, les pseudos sont normalisés (NFKC, liste blanche de caractères), et les noms réservés sont refusés sous toutes leurs formes.
- **Protections web** :
  - HTTPS imposé hors DEBUG, cookies `Secure` et `HttpOnly`, HSTS ;
  - CSP stricte, sans aucun script ni style en ligne ;
  - CSRF actif, origine des WebSockets contrôlée ;
  - propriétaire vérifié à chaque état envoyé et à chaque action reçue ;
  - trames limitées à 8 Ko et validées ;
  - affichage par `textContent`.
- **Configuration de production sûre par défaut** :
  - refus de démarrer sans clé secrète ;
  - build en échec sans mentions légales ni clé d'IA ;
  - mots de passe d'admin de 12 caractères minimum et blocage après 5 échecs.
- **Coûts et performances maîtrisés**, mesurés avec les outils du dépôt :
  - 23 appels et ≈ 38 000 jetons d'entrée par partie ;
  - débat limité à 2 tours de parole ;
  - budget de jetons par partie ;
  - réponses plafonnées à 400 jetons ;
  - tour d'IA borné à 20 s, disjoncteur après 2 pannes ;
  - coupe-circuit dans l'admin.
- **Minimisation des données** : pas de compte, pas de pistage. Les parties restent en mémoire et sont effacées à l'abandon ou 10 min après la fin. La base ne contient que des compteurs anonymes, et l'adresse IP n'est jamais écrite sur disque.
- **Transparence IA** (AI Act, art. 50) : bandeaux avant et pendant la partie, mention « (IA) » dans la liste des joueurs, badge 🤖 sur chaque message d'IA. Les IA ont pour consigne de reconnaître leur nature si on le leur demande.
- **Outillage** :
  - versions figées avec empreintes, Dependabot ;
  - CI avec `pip-audit` et `gitleaks` ;
  - 896 tests, invariants sur 300 parties, campagne de mutation ;
  - contrôle de santé `/healthz/` qui vérifie le moteur ;
  - procédure d'exploitation documentée (`docs/exploitation.md`).

---

## 5. Plan de remédiation

Chaque correction fera l'objet d'**un commit** et d'**un test**. Elle sera vérifiée en rejouant la preuve correspondante, qui doit alors ne plus reproduire le problème.

| Lot | Constats | Effort | Vérification avant/après |
|---|---|---|---|
| **0 — Avant toute ouverture** | [SEC-01](#sec-01), [QUAL-01](#qual-01) | 1 h 30 | `sec_limite_ip_proxy.py` : visiteurs distincts acceptés, faux en-tête refusé ; CI verte |
| **1 — Décision puis correction** | [FON-01](#fon-01), [QUAL-04](#qual-04) | 2 h 30 + décisions | `dispo_partie_unique.py` : temps d'occupation maximal par visiteur ; base pérenne ou export planifié |
| **2 — Avant la publication** | [QUAL-02](#qual-02), [SEC-02](#sec-02), [SEC-03](#sec-03), [RGPD-01](#rgpd-01), [IA-01](#ia-01) | 2 h 30 | `verifications_complementaires.py` |
| **3 — Juste après** | [FON-02](#fon-02), [SEC-04](#sec-04), [QUAL-03](#qual-03) | 4 h 30 | `ia_humain_designe.py` ; essai avec un lecteur d'écran |
| **4 — Quand le temps le permet** | [QUAL-05](#qual-05), [SEC-05](#sec-05), [QUAL-06](#qual-06), [QUAL-07](#qual-07) | 1 h 10 + décision | Tests associés |
| **Hors reprise** | Plusieurs parties simultanées ([FON-01](#fon-01), option 2) | 1 à 2 j | Décision d'architecture et de budget avec le studio |

Les lots 0 à 2 représentent **≈ 6 h 30** de travail, plus les décisions du studio.

### Objectifs chiffrés

| Indicateur | Aujourd'hui (mesuré) | Objectif | Outil |
|---|---|---|---|
| Visiteurs distincts accueillis par heure derrière le proxy | 3 au total | Sans limite autre que la durée des parties | `sec_limite_ip_proxy.py` |
| Contournement de la limite par un faux en-tête | possible si `--proxy-headers` | impossible | `sec_limite_ip_proxy.py` |
| Adresses IP nécessaires pour occuper le serveur en continu | 2 | ≥ 4, ou sans objet (multi-parties) | `dispo_partie_unique.py` |
| Tests en échec en CI | 3 | 0 | GitHub Actions |
| Événements de partie (INFO) dans les journaux | 0 | tous | `verifications_complementaires.py` |
| Prompts qui désignent l'humain | 5 IA sur 5, à chaque appel | 0 | `ia_humain_designe.py` |
| Contournements simples du filtre de modération | 4 sur 4 essayés | 0 | `verifications_complementaires.py` |
| Avertissements bloquants ignorés au build (`config.W001`) | 1 | 0 | `verifications_complementaires.py` |

---

<a id="limites"></a>

## 6. Limites de l'audit et questions pour le studio

**Limites**
- **Pas d'appel aux vrais modèles** (section 3). En particulier, le fournisseur de secours n'est pas testé. Il est configuré avec des modèles gratuits (`:free`) et l'option `data_collection: deny`, qui exclut les hébergeurs qui conservent les requêtes : il est possible qu'aucun hébergeur gratuit ne réponde à cette exigence, ce qui rendrait le secours inopérant. Deux appels réels suffisent à le vérifier.
- **Hébergeur** : le comportement réel du proxy de Render (format de `X-Forwarded-For`, nombre d'adresses de proxy) et l'expiration de la base gratuite sont déduits de la configuration et de la documentation du projet. Ils sont à confirmer sur le service réel.
- **Interface** : pas de test dans un navigateur ni avec un lecteur d'écran. [QUAL-03](#qual-03) vient de la lecture du code.
- **Analyse juridique** : regard technique, pas un avis juridique. Il reste à confirmer auprès des fournisseurs :
  - les clauses contractuelles types annoncées sur la page de confidentialité ;
  - la conservation des requêtes chez Groq, sur laquelle aucune option n'est envoyée, contrairement à OpenRouter.
- **Charge** : aucun test de charge ; le service tourne en un seul processus, sur une seule instance gratuite.
- **Durées mesurées** ([FON-01](#fon-01)) : les rôles sont tirés au hasard à chaque exécution, donc les chiffres varient d'une exécution à l'autre. Ils sont donnés en ordre de grandeur.

**Questions pour le studio**
1. Une seule partie à la fois est-elle acceptable pour l'ouverture, avec une file d'attente, ou faut-il plusieurs parties simultanées ([FON-01](#fon-01)) ?
2. Le budget permet-il une base de données payante, qui n'expire pas ([QUAL-04](#qual-04)) ?
3. Quelle licence pour le code ([QUAL-06](#qual-06)) ?
4. Si le coupe-circuit est activé, faut-il continuer les parties avec une IA scriptée, ou refuser d'en lancer ([IA-01](#ia-01)) ?

---

## 7. Index des preuves

Toutes les commandes se lancent depuis la racine du dépôt, avec les dépendances de `requirements-dev.txt`, en ajoutant le dossier des scripts au chemin Python :

```
PYTHONPATH=.:<chemin>/preuves/scripts python <chemin>/preuves/scripts/<script>.py
```

Aucun script ne consomme de crédits d'IA. Les sorties de référence du 10 décembre 2026 sont dans `preuves/sorties/`.

| Script (`preuves/scripts/`) | Constats | Ce qu'il montre |
|---|---|---|
| `sec_limite_ip_proxy.py` | [SEC-01](#sec-01) | Avec un vrai serveur Daphne : visiteurs distincts refusés sans `--proxy-headers`, limite contournée par un faux en-tête avec |
| `dispo_partie_unique.py` | [FON-01](#fon-01) | 45 parties jouées par un « joueur lent » : durée d'occupation par rôle, autre visiteur refusé à chaque essai |
| `ia_humain_designe.py` | [FON-02](#fon-02) | Le prompt réel d'une IA villageoise désigne l'humain |
| `verifications_complementaires.py` | [SEC-04](#sec-04), [QUAL-02](#qual-02), [SEC-02](#sec-02), [QUAL-01](#qual-01), [SEC-03](#sec-03), [QUAL-05](#qual-05) | Contournements du filtre, journaux INFO perdus, build qui accepte `/admin/`, tests dépendants du `.env`, Tailwind non figé, plantage sur une variable mal saisie |
| `sorties/mesures_cout_latence_outils_du_depot.txt` | section 4 | Mesures de coût et de latence avec les outils du dépôt (`audit/preuves/scripts/`) |
| `sorties/campagne_mutation.txt` | section 2 | 15 mutants détectés sur 15, une fois les deux ancres corrigées |

---

## 8. Constats détaillés

Chaque fiche indique le niveau, la catégorie, la preuve, l'impact, la recommandation et l'estimation.

<a id="sec-01"></a>

### 🔴 SEC-01 — Derrière le proxy, la limite par IP ferme le site à tous

**Catégorie** : Sécurité · Disponibilité. **Preuve** : `sec_limite_ip_proxy.py`, `sorties/sec_limite_ip_proxy.txt`.

**Constat.** Pour protéger le quota d'IA, chaque adresse IP peut lancer au plus 3 parties par heure (`game/session.py:63`). L'adresse est lue dans `REMOTE_ADDR` (`game/views.py:59-62`). Derrière le proxy de Render, cette adresse est celle du proxy, sauf si Daphne est lancé avec `--proxy-headers`, ce que le commentaire du code rappelle. Or `render.yaml:15` lance `daphne -b 0.0.0.0 -p $PORT config.asgi:application`, sans cette option.

**Preuve.** Un vrai serveur Daphne local reçoit des requêtes portant l'en-tête `X-Forwarded-For` d'un proxy :

| Lancement | Résultat |
|---|---|
| Comme dans `render.yaml` | 5 visiteurs différents : les 3 premiers jouent, **les visiteurs 4 et 5 sont refusés** (« Trop de parties lancées depuis ta connexion ») sans avoir jamais joué |
| Avec `--proxy-headers` | Une même machine est bien refusée à sa 4e partie, mais avec un faux `X-Forwarded-For: 10.0.0.N` elle lance **autant de parties qu'elle veut** |

Daphne retient la **première** valeur de `X-Forwarded-For` (`daphne/utils.py`, `split(",")[0]`), qui est celle envoyée par le client. Le proxy ajoute la vraie adresse **à la fin**.

**Impact.**
- Le site accueille au plus 3 parties par heure, tous joueurs confondus (au moins par adresse de proxy).
- Le message affiché accuse à tort le visiteur.
- La correction la plus évidente supprime la protection contre l'abus du quota d'IA.

**Recommandation.**
- Garder Daphne sans `--proxy-headers`.
- Dans `_client_ip`, lire la **dernière** entrée de `X-Forwarded-For`, celle ajoutée par le proxy, seulement quand une variable d'environnement indique que l'application est derrière ce proxy.
- Ajouter un test avec un en-tête falsifié.
- Vérifier le format réel de l'en-tête sur Render avec une requête de test.

**Estimation.** 1 h.

<a id="fon-01"></a>

### 🟠 FON-01 — Une seule partie pour tout le serveur, qu'un visiteur peut garder

**Catégorie** : Disponibilité · Fonctionnel. **Preuve** : `dispo_partie_unique.py`, `sorties/dispo_partie_unique.txt`.

**Constat.** L'état de jeu est un objet unique en mémoire (`game/session.py:649`, `session = GameSession()`). Tant qu'une partie est en cours, toute autre tentative est refusée (`game/session.py:278`) et l'accueil affiche « Partie déjà en cours ». Une partie n'est abandonnée que dans trois cas :
- plus aucun onglet n'est ouvert depuis 30 s ;
- le joueur a laissé passer 3 délais d'affilée ;
- la partie dépasse 45 min.

Un joueur qui répond juste avant chaque échéance (75 s) n'est jamais considéré comme inactif.

**Preuve.** 45 parties sont jouées par le vrai moteur. Le « joueur » est un programme qui répond à chaque demande sans jamais dépasser le délai. On en déduit la durée en production (75 s par demande, sans compter le temps de réponse des vraies IA) :

| Rôle choisi | Demandes à l'humain par partie (médiane) | Durée en production |
|---|---|---|
| Villageois | 3 | ≈ 4 min (max 14) |
| Sorcière | 7 | ≈ 9 min (max 16) |
| Loup | 10 | ≈ 12 min (max 19) |

Pendant chaque partie, un autre visiteur a été refusé **à chaque essai**. Avec 3 parties par heure et par adresse, une seule adresse occupe le serveur ≈ 38 min par heure ; **deux adresses suffisent pour l'occuper en continu**. Avec le contournement de [SEC-01](#sec-01), une seule suffit.

**Impact.** Même en usage normal, le site n'accueille que quelques joueurs par heure, et chacun bloque les autres pendant toute sa partie. Un visiteur malveillant peut rendre le jeu indisponible pour tous sans compétence particulière, avec un navigateur laissé ouvert et des réponses lentes. La gravité est « haute » et non « critique » parce que la limite d'une partie à la fois est annoncée sur l'accueil.

**Recommandation.** Décision du studio entre deux voies :
1. **Une partie à la fois, assumée** :
   - durée maximale ramenée à 20-25 min ;
   - délai humain plus court en fin de partie ;
   - file d'attente avec position et temps d'attente estimé affichés ;
   - limite de parties comptée par visiteur une fois [SEC-01](#sec-01) corrigé.
2. **Plusieurs parties simultanées** : un registre de parties indexé par identifiant, un groupe de diffusion par partie, et une limite globale de parties en cours pour protéger le quota d'IA.

**Estimation.** Option 1 : 2 h. Option 2 : 1 à 2 j.

<a id="qual-04"></a>

### 🟣 QUAL-04 — La base gratuite expire après 30 jours, et le coupe-circuit avec elle

**Catégorie** : Exploitation.

**Constat.** `render.yaml` déclare une base PostgreSQL `plan: free` et rappelle qu'elle « expire 30 jours après sa création » (`render.yaml:58-61`). Elle contient :
- le suivi des coûts (tables `Game` et `RoundCost`) ;
- **le coupe-circuit des appels IA** (`monitoring.AISwitch`).

Une fois la base supprimée :
- le coupe-circuit, faute de pouvoir lire son réglage, **laisse passer les appels** (`monitoring/killswitch.py:34-36`), et il n'existe plus aucun moyen d'arrêter les appels sans redéployer ;
- chaque appel d'IA journalise une erreur d'écriture du coût ;
- le build lance `migrate` sur une base absente, ce qui devrait le faire échouer (à confirmer sur Render).

**Impact.** Au bout de 30 jours, l'exploitant perd son seul levier d'urgence sur la dépense d'IA, et peut-être la possibilité de déployer un correctif. Une procédure d'export manuelle est documentée (`docs/exploitation.md`), mais rien ne la déclenche ni ne la rappelle.

**Recommandation.**
- Base payante, ou recréation planifiée avec rappel au calendrier et export (`manage.py export_couts`).
- Rendre le coupe-circuit pilotable aussi par une variable d'environnement (`AI_CALLS_ENABLED=0`), lisible sans base.

**Estimation.** 30 min, plus la décision de budget.

<a id="qual-01"></a>

### 🔵 QUAL-01 — CI rouge : tests dépendants du `.env` local

**Catégorie** : Qualité (tests, CI). **Preuve** : `verifications_complementaires.py` (section QUAL-01), exécution GitHub Actions `48340826201`.

**Constat.** Depuis le 9 décembre, la CI échoue sur `dev` : 3 échecs, 893 réussites.
- `BuildAIProviderTests::test_both_keys_put_groq_first_and_openrouter_as_fallback`
- `BuildAIProviderTests::test_openrouter_key_only_uses_openrouter_alone`
- `AIProviderKeysCheckTests::test_silent_with_one_key_or_with_the_scripted_ai`

**Cause.** `OpenRouterClient` n'a pas de liste de modèles par défaut (`agents/client.py:283-288`) : sans `OPENROUTER_MODELS`, il n'est jamais construit. Les tests fixent les clés d'API, mais pas les listes de modèles. `config/settings.py:17` charge le `.env` du poste, qui les définit ; en CI, il n'y a pas de `.env`. Sans ces deux variables, les 3 mêmes tests échouent en local.

Par ailleurs, la campagne de mutation fournie dans le dépôt (`audit/preuves/scripts/qual03_tests_mutation.py`) s'arrête au mutant M04 : deux lignes qu'elle modifie ont changé. Une fois ses deux ancres mises à jour, elle détecte 15 mutants sur 15.

**Impact.** Une CI qui reste rouge n'est plus regardée : un vrai échec passerait inaperçu. Une pull request a d'ailleurs été fusionnée malgré cet échec.

**Recommandation.**
- Fixer `GROQ_MODELS` et `OPENROUTER_MODELS` dans ces tests.
- Ne pas charger le `.env` quand les réglages de test sont utilisés.
- Mettre à jour les ancres de la campagne de mutation.
- Rendre la CI obligatoire avant toute fusion sur `dev` et `main`.

**Estimation.** 30 min.

<a id="qual-02"></a>

### 🔵 QUAL-02 — Journaux d'information perdus

**Catégorie** : Exploitation (journaux). **Preuve** : `verifications_complementaires.py` (section OPS-01).

**Constat.** Le code journalise les événements de partie (début, fin, abandon et sa raison) au niveau INFO (`game/session.py:350`, `:477`), mais `config/settings.py` ne définit aucune configuration `LOGGING`. Seul le gestionnaire de dernier recours de Python s'applique, et il n'affiche que WARNING et au-delà, sans date. Vérifié : un message INFO n'apparaît pas, un WARNING oui.

**Impact.** En production, impossible de savoir combien de parties ont eu lieu, combien ont été abandonnées et pourquoi (inactivité, durée maximale…), ni de dater un incident. C'est pourtant l'information nécessaire pour trancher [FON-01](#fon-01).

**Recommandation.** Configurer `LOGGING` : sortie standard (récupérée par Render), format horodaté, niveau INFO pour `game`, `agents` et `monitoring`. Garder la règle actuelle : jamais de pseudo ni de contenu de message.

**Estimation.** 30 min.

<a id="fon-02"></a>

### 🔵 FON-02 — Chaque IA sait quel joueur est l'humain

**Catégorie** : Fonctionnel (prompts). **Preuve** : `ia_humain_designe.py`.

**Constat.** Le prompt système de chaque IA commence par « Tu es Sarah, un agent IA qui joue au Loup-Garou **avec un joueur humain** et d'autres agents IA » (`agents/prompts.py:52`). Chaque message de jeu liste les joueurs avec leur identifiant interne, et l'humain est toujours `human` (`engine/roster.py:41-42`) : « Joueurs vivants : **human (Camille)**, ia_1 (Amaury)… ».

**Impact.** Le principe du jeu veut que personne ne sache qui est qui. Ici, toutes les IA savent qui est le seul humain et peuvent :
- le cibler ou le ménager pour cette raison ;
- le mentionner dans le débat ;
- se coordonner implicitement contre lui.

L'effet réel sur les votes n'est pas mesuré (section 3).

**Recommandation.**
- Identifiants neutres et mélangés à chaque partie (`j1` à `j6`), traduits vers les identifiants internes quand le moteur reçoit une cible.
- Consigne « tous les joueurs sont des villageois du même village ; ne parle jamais de la nature des joueurs ».
- Garder la consigne de reconnaître être une IA si on le demande sincèrement (AI Act).
- Ajouter un test qui vérifie qu'aucun prompt ne contient `human` ni « humain ».

**Estimation.** 1 h 30.

<a id="sec-02"></a>

### 🔵 SEC-02 — Adresse d'admin par défaut acceptée au build

**Catégorie** : Sécurité (configuration). **Preuve** : `verifications_complementaires.py` (section SEC-02).

**Constat.** L'adresse de l'admin vient de `DJANGO_ADMIN_URL`, avec `/admin/` par défaut. Le contrôle qui signale l'adresse par défaut est un **avertissement** (`config/checks.py:13-16`). Le build lance `check --deploy --fail-level ERROR`, qui ne s'arrête que sur les erreurs. Vérifié : sans la variable, le contrôle sort avec le code 0.

**Impact.** Si la variable est oubliée, l'admin est publié à l'adresse que visent tous les robots. Le mot de passe de 12 caractères et le blocage après 5 échecs limitent le risque.

**Recommandation.** Une erreur hors DEBUG, comme pour les mentions légales et les clés d'IA, qui font déjà échouer le build.

**Estimation.** 15 min.

<a id="sec-03"></a>

### 🔵 SEC-03 — Exécutable Tailwind téléchargé sans version figée

**Catégorie** : Sécurité (chaîne d'approvisionnement). **Preuve** : `verifications_complementaires.py` (section SEC-03).

**Constat.** Le build lance `python manage.py tailwind build`. Sans `TAILWIND_CLI_VERSION`, `django-tailwind-cli` demande à GitHub la **dernière** version et télécharge l'exécutable correspondant, sans vérification d'empreinte. Les dépendances Python, elles, sont figées avec empreintes (`requirements.lock`, `--require-hashes`).

**Impact.** Le build n'est pas reproductible : une nouvelle version de Tailwind peut changer le rendu ou casser le build. Un exécutable téléchargé et exécuté à chaque déploiement échappe aux contrôles mis en place pour le reste des dépendances.

**Recommandation.** Figer `TAILWIND_CLI_VERSION` dans les réglages, ou committer le CSS compilé et retirer l'étape du build.

**Estimation.** 15 min.

<a id="sec-04"></a>

### 🔵 SEC-04 — Filtre de modération facile à contourner

**Catégorie** : Sécurité · Conformité. **Preuve** : `verifications_complementaires.py` (section MOD-01).

**Constat.** Les messages du joueur et ceux des IA passent par `agents/moderation.py`, une liste de mots et d'expressions comparée après normalisation de la casse, des accents et des espaces multiples. Le module le présente lui-même comme une mesure basique.

| Texte | Bloqué |
|---|---|
| `sale arabe` | oui |
| `sale arab3` | non |
| `s a l e  a r a b e` | non |
| `sale_arabe` | non |
| `sale.arabe` | non |

**Impact.** Limité côté joueur : il est le seul humain de la partie, et ses messages ne sont lus que par les IA et leurs fournisseurs. Le risque principal vient des **réponses des IA**, générées par des modèles gratuits et affichées à un public de 15 ans et plus.

**Recommandation.**
- Modèle de modération chez un fournisseur déjà utilisé (par exemple un modèle de garde disponible chez Groq), appliqué d'abord aux réponses des IA, avec repli sur le filtre actuel s'il est injoignable.
- À défaut, normaliser chiffres et séparateurs avant comparaison.

**Estimation.** 1 h 30.

<a id="ia-01"></a>

### 🔵 IA-01 — Coupe-circuit : IA remplacées en silence par des phrases préécrites

**Catégorie** : AI Act · Transparence.

**Constat.** Quand l'exploitant coupe les appels IA dans l'admin, `KillSwitchProvider` (`game/providers.py:390-401`) répond à la place des modèles avec l'IA scriptée de développement. Elle utilise 5 phrases fixes, des votes au hasard et aucune potion de poison. La partie continue sans aucune indication à l'écran, alors que la page de confidentialité affirme que les messages « sont générés automatiquement par des modèles de langage ».

**Impact.** Le joueur croit jouer contre des modèles de langage et joue contre un script. L'information de transparence devient inexacte, et l'expérience de jeu se dégrade sans explication.

**Recommandation.** Choisir l'une des deux options (question au studio) :
- refuser de lancer une partie quand le coupe-circuit est actif, avec un message sur l'accueil ;
- afficher un bandeau « IA indisponibles : personnages scriptés » et un badge adapté.

**Estimation.** 45 min.

<a id="rgpd-01"></a>

### 🔵 RGPD-01 — Les mentions légales promettent une action impossible

**Catégorie** : Juridique (information).

**Constat.** Les règles d'usage affirment que « l'éditeur peut interrompre une partie qui ne respecte pas ces règles » (`game/templates/game/legal.html:39`). Aucun outil ne le permet : l'admin ne donne accès qu'aux compteurs de coût et au coupe-circuit. L'éditeur ne voit pas non plus les messages, ce qui est un bon choix de minimisation.

**Impact.** L'information donnée au joueur est inexacte, et l'éditeur n'a aucun moyen d'agir face à un abus signalé, en particulier un visiteur qui occupe le serveur ([FON-01](#fon-01)).

**Recommandation.** Ajouter dans l'admin une action « arrêter la partie en cours », qui réutilise l'abandon existant et efface les données. Sinon, retirer la phrase.

**Estimation.** 45 min.

<a id="qual-03"></a>

### 🔵 QUAL-03 — Fils de discussion relus en entier par les lecteurs d'écran (à vérifier)

**Catégorie** : Accessibilité.

**Constat.** Le salon du village et celui des loups sont des zones `aria-live="polite"` (`play.html:54`, `:59`). À chaque nouveau message, `renderLog` vide la zone et la reconstruit entièrement (`play.js:55`, `replaceChildren`).

**Impact probable.** Avec la plupart des lecteurs d'écran, tous les nœuds insérés dans une zone `aria-live` sont annoncés : chaque nouveau message ferait relire tout le fil. Ce constat vient de la lecture du code et n'a pas été testé avec un lecteur d'écran.

**Recommandation.** N'ajouter que les nouveaux messages, puis vérifier avec NVDA ou VoiceOver.

**Estimation.** 1 h 30.

<a id="qual-05"></a>

### ⚪ QUAL-05 — Une variable de durée mal saisie empêche le démarrage

**Catégorie** : Robustesse (configuration). **Preuve** : `verifications_complementaires.py` (section CONF-01).

`HUMAN_TIMEOUT_S`, `DEBATE_DURATION_S`, `IDLE_ABANDON_S` et `PHASE_PAUSE_S` sont convertis directement par `int()` ou `float()` (`config/settings.py:183-190`). Vérifié : `HUMAN_TIMEOUT_S=75s` fait planter le démarrage (`ValueError`). Une fonction tolérante (`env_int`), qui journalise et reprend la valeur par défaut, existe déjà dans le même fichier pour `AI_TOKEN_BUDGET`. **Recommandation** : l'utiliser aussi pour ces variables (et une version décimale pour les deux dernières). **Estimation** : 15 min.

<a id="sec-05"></a>

### ⚪ SEC-05 — Durcissement de l'admin et du HSTS

**Catégorie** : Sécurité (durcissement).

- Le blocage après 5 échecs se fait par identifiant (`config/settings.py:92`). C'est un choix justifié, puisque l'adresse IP n'est pas fiable derrière le proxy ([SEC-01](#sec-01)). Mais toute personne qui connaît l'identifiant et l'adresse de l'admin peut bloquer l'accès de l'exploitant pendant 1 h. **Recommandation** : identifiant d'admin non trivial (pas `admin`).
- HSTS est réglé à 1 h (`config/settings.py:143`), en attendant de confirmer le HTTPS en production. **Recommandation** : passer `SECURE_HSTS_SECONDS` à 1 an une fois le site validé, et l'inscrire dans la procédure de mise en ligne.

**Estimation** : 15 min.

<a id="qual-06"></a>

### ⚪ QUAL-06 — Pas de licence

**Catégorie** : Juridique. Aucun fichier `LICENSE` : par défaut, personne n'a le droit de réutiliser le code. **Recommandation** : décision du studio avant publication du dépôt (licence libre de type MIT, ou licence restrictive pour garder un contrôle commercial).

<a id="qual-07"></a>

### ⚪ QUAL-07 — Petites incohérences

**Catégorie** : Qualité.
- `_report_usage` et `_report_call` (`agents/client.py:189`, `:200`) avalent toute exception sans trace (`except Exception: pass`). Le choix est voulu (le suivi ne doit pas faire échouer un appel), mais une panne de l'affichage des jetons passerait inaperçue. **Recommandation** : un avertissement dans les journaux.
- `logger` est déclaré deux fois dans `agents/provider.py` (lignes 30 et 33).
- La CI utilise des actions GitHub que GitHub signale en fin de vie (Node.js 20) : `actions/checkout@v4`, `actions/setup-python@v5` et `gitleaks/gitleaks-action@v2`. **Recommandation** : monter de version (Dependabot, déjà configuré, le proposera).

**Estimation** : 40 min.
