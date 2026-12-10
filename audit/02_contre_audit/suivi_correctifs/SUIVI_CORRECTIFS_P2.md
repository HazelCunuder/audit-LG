# Suivi des correctifs P2 — contre-audit

Ce document complète [`RAPPORT_CONTRE_AUDIT.md`](../RAPPORT_CONTRE_AUDIT.md) et [`REPARTITION_TACHES.md`](../REPARTITION_TACHES.md) pour le bloc P2 (agents IA, coûts, CI) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise, à traiter une fois les tâches prévues terminées ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

| Constat | Niveau | Détail | Correctif proposé |
|---|---|---|---|
| Test instable : `game/tests/test_session.py::LoggingTests::test_automatic_abandon_reason_is_logged` (ajouté par QUAL-01) | 🔵 CI | Repéré pendant COUT-06 : il échoue 2 fois sur 40 lancé seul, et peut donc faire échouer la CI au hasard. Le rôle de l'humain est tiré au sort : s'il est tué la première nuit, la partie scriptée (sans délai) se termine avant le délai d'abandon de 0,1 s, et aucun abandon n'est journalisé. | Lancer la partie avec un humain loup (`session.start("owner", "Alice", Role.LOUP)`), sollicité dès la première nuit, comme les tests de `game/tests/test_web.py` : 0 échec sur 40. |

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `fix(RGPD-08 b): declare the budget banner sessionStorage on the privacy page`

**Problème.** Le bandeau « limite d'IA atteinte » de COUT-01 (P2) se souvient d'avoir été fermé grâce au `sessionStorage` du navigateur. La page de confidentialité annonçait « seuls deux cookies techniques » et ne listait que `sessionid` et `csrftoken` ([RGPD-08](../RAPPORT_CONTRE_AUDIT.md#rgpd-08), point 3). Ce stockage est exempté de consentement, mais il doit être signalé. Les autres points de RGPD-08 (partie a) ont été corrigés par P3.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Page de confidentialité | `game/templates/game/privacy.html` | « En bref » mentionne le choix d'affichage gardé le temps de l'onglet. La section 6 devient « Cookies et stockage dans le navigateur » et décrit `loupgarou.budgetBannerClosed` : à quoi il sert, ce qu'il contient (« 1 »), qu'il n'est jamais envoyé au serveur et qu'il disparaît à la fermeture de l'onglet. Elle explique aussi pourquoi aucun consentement n'est demandé : il mémorise un choix d'affichage fait par le joueur. Le nom de la clé peut passer à la ligne (`break-all`) : sans cela, il débordait de la page sur un écran de 320 px (mesuré dans Chrome). |
| Tests | `game/tests/test_web.py` | À la suite des tests de RGPD-08 a : chaque clé de stockage écrite par le JavaScript du jeu doit figurer sur la page, sans `localStorage`, IndexedDB ni cookie écrit en JavaScript ; la valeur « 1 » et le `sessionStorage` annoncés sont bien ceux du code. Une nouvelle clé ajoutée sans mise à jour de la page fait échouer le test. |

**Cohérence du jeu.** Aucun changement de comportement : seule l'information du joueur change.

**Tests.**
- 1 088 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff check` sans remarque. Une exécution dans les conditions de la CI a buté sur le test instable connu `test_automatic_abandon_reason_is_logged` ([QUAL-20](../RAPPORT_CONTRE_AUDIT.md#qual-20) b, bloc P1) ; les deux suivantes étaient vertes.
- Contre-épreuves : avec l'ancienne page, le test échoue ; avec une clé `localStorage` ajoutée au JavaScript sans la déclarer, aussi.
- Affichage : page rendue dans Chrome avec le CSS compilé, à 320 et 375 px de large : aucun débordement.

**Limites connues.**
- L'espace d'administration (réservé à l'éditeur) utilise le `localStorage` de Django pour ses préférences d'affichage (barre latérale, thème). Il ne concerne pas les joueurs et n'est pas décrit sur leur page.
- Exemption de consentement : la CNIL exempte les traceurs de personnalisation de l'interface quand elle est « un élément intrinsèque et attendu du service » ([Cookies et traceurs : que dit la loi ?](https://cnil.fr/fr/cookies-traceurs-que-dit-la-loi)). Ses lignes directrices et sa recommandation ont été modifiées (délibération n° 2025-131, questions-réponses du 29 avril 2026) ; leur texte intégral n'a pas été relu pour ce correctif. La page ne cite donc pas la CNIL et dit seulement pourquoi aucun consentement n'est demandé.
- « Effacé à la fermeture de l'onglet » : c'est le fonctionnement du `sessionStorage`. Un navigateur qui rouvre les onglets fermés peut toutefois le restaurer avec l'onglet.

### `fix(PERF-02): share the AI turn deadline across retries and bound each HTTP request`

**Problème.** PERF-01 (P2) promettait 20 s au plus par tour d'IA, mais l'échéance portait sur chaque appel ([PERF-02](../RAPPORT_CONTRE_AUDIT.md#perf-02)).
- Une relance repartait avec 20 s neuves : relance d'un vote invalide par le moteur (FON-03), relance du message refusé d'un loup pendant le débat (FON-02). Un vote d'IA pouvait prendre 39 s.
- Le délai de `requests` (8 s) porte sur chaque lecture du réseau, pas sur la requête : une réponse envoyée au compte-gouttes tenait 40 s.

**Options étudiées.**
- *Retirer les relances* : écarté. Une relance rapide (vote invalide rendu en 2 s) reste utile, et elle évite un vote attribué d'office.
- *Passer l'échéance en paramètre jusqu'au client* : écarté. Il aurait fallu changer la signature de `complete()` dans toute la chaîne et dans tous les faux clients des tests.
- *Retenu* : le moteur marque les tentatives d'un même tour d'un `turn_id` ; l'adaptateur IA ouvre un `ai_turn` ; `TurnDeadlineClient` donne la même échéance à tous les appels de ce tour. Pour HTTP, la session partagée lit le corps en flux avec une échéance globale ; les appels `session.post(…)` et les faux clients des tests ne changent pas.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Moteur | `engine/provider.py` | `request_with_retry` donne le même `turn_id` à toutes les tentatives d'un tour ; le contrat d'`ActionProvider` le décrit. Le moteur ne sait rien du temps des IA : il dit seulement quelles tentatives forment un tour. |
| Échéance du tour | `agents/client.py`, `agents/provider.py` | `ai_turn(turn_id)` et `TurnDeadlineClient` : les appels d'un même tour partagent l'échéance de 20 s ; un appel sans tour déclaré garde la sienne. Sans temps restant, aucun appel ne part (`TurnDeadlineExceeded`). Ce n'est pas une panne : ni « IA injoignables » ni disjoncteur. Le loup dont la relance n'a plus le temps garde son tour sans message (comportement de FON-17). |
| Durée d'une requête | `agents/client.py` | `_BoundedSession` lit le corps avec `read1`, qui rend la main dès qu'un octet arrive, et ramène le délai de la socket au temps restant avant chaque lecture : une requête dure au plus son délai, en tout. Une réponse trop lente compte comme un délai dépassé, et le modèle suivant prend le relais. |
| Tests | `tests/agents/test_turn_deadline.py` (nouveau) | Échéance partagée, tours distincts, tour sans temps restant, relance tardive, ménage des tours finis, disjoncteur intact, `turn_id` du moteur ; vote invalide lent (preuve du contre-audit), vote invalide rapide toujours relancé, relance d'un loup au débat ; serveur local qui répond au compte-gouttes en HTTP/1.0 et 1.1, dernière lecture coupée à l'échéance, réponse normale et compressée lue en entier ; connexion réutilisée qui retrouve son délai complet après une lecture écourtée. |

**Cohérence du jeu.** En fonctionnement normal, rien ne change : une réponse prend quelques secondes, et une relance rapide a encore presque tout son temps. Seuls les tours lents sont écourtés : l'IA passe son tour ou reçoit un vote d'office, comme le prévoyait PERF-01.

**Tests.**
- 1 086 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff check` sans remarque. Les tests qui mesurent le temps ont été lancés 15 à 20 fois, sans échec ; leurs marges laissent 0,5 s de chaque côté pour une machine de CI lente.
- Contre-épreuves : sans tour partagé, 7 tests échouent ; avec la session de `requests` seule, 2 ; sans réduction du délai de la socket, 2.
- Preuves du contre-audit (Hazel) :
  - `perf_tour_complet.py` : plus long tour d'une IA 39 s → 19,5 s ; phase de vote 156 s et 8 appels → 98 s et 5 appels ; même nombre de votes attribués d'office ;
  - `perf_goutte_a_goutte.py` : 40 s → 8 s, puis échec propre et passage au modèle suivant.
- Preuve PERF-01 (`perf01_latence_pire_cas.py`) rejouée sans changement : 20 s par tour en panne totale.

**Limites connues.**
- La borne totale suppose de retrouver la socket de la réponse. Quand le serveur ferme la connexion après sa réponse, http.client la détache, et elle se lit sous la réponse de http.client (attribut interne). Si une future version de `requests` ou d'urllib3 la déplaçait, la requête pourrait dépasser son délai d'au plus une lecture (8 s) ; les tests HTTP/1.0 et 1.1 le détecteraient.
- Le délai de connexion n'est pas touché : il reste celui de `requests`, au plus le délai de la requête.
- Une relance du moteur qui n'a plus le temps est abandonnée sans journal : comme un tour d'IA en échec, elle se traduit par un vote attribué d'office.

### `fix(COUT-06): cap the site-wide daily AI token budget`

**Problème.** Le budget de COUT-01 est propre à chaque partie, alors que les quotas gratuits des fournisseurs sont partagés par tous les joueurs ([COUT-06](../RAPPORT_CONTRE_AUDIT.md#cout-06)). Une quinzaine de parties par jour épuisaient le quota de Groq. Les parties suivantes se jouaient avec des IA muettes et des votes tirés au sort, et le joueur ne voyait que « IA injoignables ».

**Options étudiées.**
- *Lire les en-têtes `x-ratelimit-remaining-tokens` de Groq* (piste de la fiche) : écartée. D'après la [documentation de Groq](https://console.groq.com/docs/rate-limits), cet en-tête compte les jetons **par minute** ; seuls les en-têtes de requêtes portent sur la journée. Il ne dit rien du quota quotidien de jetons, le facteur limitant.
- *Compteur en mémoire remis à zéro chaque jour* : écarté. Il repart de zéro à chaque redémarrage ou mise en veille du serveur (offre gratuite de Render), donc plusieurs fois par jour.
- *Somme des jetons enregistrés en base (`RoundCost`)* : retenue. Les chiffres existent déjà (COUT-01), survivent aux redémarrages et se consultent dans l'admin.
- *Au-delà du budget, jouer avec l'IA scriptée* : écarté. Le joueur viendrait affronter des IA de langage et recevrait des réponses toutes faites. L'IA scriptée reste réservée au coupe-circuit d'urgence (COUT-04).

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Comptage | `monitoring/daily_budget.py` (nouveau) | `tokens_used_last_24h()` additionne les jetons des parties lancées dans les dernières 24 heures. La fenêtre glissante reste prudente quelle que soit l'heure de remise à zéro chez le fournisseur. `daily_budget_reached()` est toujours faux avec l'IA scriptée ; si la base est illisible, les parties restent permises et l'erreur est journalisée, comme pour le coupe-circuit. L'accueil réutilise une lecture de moins de 30 secondes : sinon, chaque visite interrogerait la base, et une base expirée écrirait une erreur complète dans les journaux à chaque visite. Le lancement d'une partie relit toujours la base. |
| Réglage | `agents/client.py`, `config/settings.py`, `.env.example` | `AI_DAILY_TOKEN_BUDGET`. Par défaut : le quota gratuit de Groq (3 modèles × 200 000) moins le budget de partie réellement configuré (`AI_TOKEN_BUDGET`), soit 450 000. Une seule partie tourne à la fois : la dernière lancée sous le seuil reste donc sous le quota, même si elle consomme tout son budget, et cela reste vrai si l'exploitant change `AI_TOKEN_BUDGET`. `0` = aucune nouvelle partie. |
| Accueil | `game/views.py`, `game/templates/game/home.html` | Budget atteint : « Les IA du village se reposent », avec l'explication (IA gratuites, partagées, quota du jour) et sans formulaire. Le joueur qui a une partie en cours peut toujours la reprendre. |
| Lancement | `game/views.py` | Le lancement est refusé (`?erreur=quota`, message dédié si le budget est atteint entre l'affichage et le clic) et journalisé pour l'exploitant, sans pseudo ni adresse IP. Une partie en cours n'est jamais interrompue. |
| Documentation | `README.md`, `docs/exploitation.md` | Le réglage, son calcul, et quoi faire en changeant de modèles ou d'offre. |
| Tests | `monitoring/tests/test_daily_budget.py` (nouveau) | Fenêtre de 24 h, seuil atteint à la limite et pas avant, budget qui se libère, IA scriptée jamais limitée, base illisible ; valeur par défaut, qui suit `AI_TOKEN_BUDGET` et cède à un réglage explicite ; lecture mise en cache pour l'accueil (aucune requête pendant 30 s, une seule erreur journalisée), relue au lancement ; accueil, refus du lancement, reprise de sa partie, message de refus tardif. |

**Cohérence du jeu.** Une partie lancée se joue jusqu'au bout avec de vraies IA (ou s'arrête au budget de partie de COUT-01, avec son message). Au lieu de parties muettes sans explication, le joueur sait avant de commencer que le jeu est indisponible, et pourquoi.

**Tests.**
- 1 004 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff check` sans remarque ; `makemigrations --check` sans changement (aucune table ajoutée).
- Contre-épreuve : sans le contrôle dans les vues, 4 tests échouent (accueil, lecture en cache, refus du lancement, reprise).
- Stabilité : nouveaux tests lancés 30 fois, `game/` et `monitoring/` 12 fois. Le seul échec observé vient d'un test instable antérieur, sans lien avec ce correctif (section 1).

**Limites connues.**
- La valeur par défaut suppose les 3 modèles Groq par défaut et le quota gratuit, d'après la documentation de Groq consultée le 10 décembre ; le quota réel se lit dans la console Groq (page *Limits*). Les jetons d'OpenRouter, appelé en secours, sont comptés dans le même budget : c'est prudent, pas exact.
- Si la base de suivi est injoignable ou expirée (offre gratuite, 30 jours), le budget ne peut plus être compté et les parties restent permises.
- Fenêtre glissante de 24 heures : si le fournisseur remettait son quota à zéro à heure fixe, le site resterait fermé plus longtemps que nécessaire. L'exemple de la documentation de Groq (quota de requêtes du jour rétabli « dans 2 min 59 s ») suggère une recharge progressive, que la fenêtre glissante suit bien ; à confirmer sur le compte réel.
- Chaque lancement refusé est journalisé : un joueur qui insiste ajoute une ligne par clic.
- Le message « réessaie dans quelques heures » reste approximatif : l'heure exacte dépend de la consommation des parties des dernières 24 heures.
- Reste à décider par le studio : offre payante ou parties plus économes, et la valeur du budget qui en découle.

### `fix(FON-16): detect paraphrased betrayal of the wolf ally`

**Problème.** Le filtre anti-fuite de FON-02 ne reconnaissait que quelques tournures précises. Sur les 13 fuites de la preuve du contre-audit, il en laissait passer 11 ([FON-16](../RAPPORT_CONTRE_AUDIT.md#fon-16)), par exemple « Baptiste est aussi un loup-garou » ou « Hier soir, Baptiste voulait Sarah, moi je préférais Ines ». Un loup IA pouvait ainsi dénoncer son allié en public, et avec lui l'humain s'il est loup.

**Options étudiées.**
- *Ne plus rappeler le nom de l'allié dans le prompt de jour* (première piste de la fiche) : écartée. Un loup qui ignore qui est son allié risque de voter contre lui ou de mal défendre son camp ; connaître son partenaire est le cœur du rôle.
- *Reconnaître la dénonciation de l'allié* : retenue. Le filtre connaît le pseudo de l'allié vivant et examine chaque phrase.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Filtre, allié nommé | `agents/provider.py` | `leaks_wolf_secret(message, allies)` : une phrase qui associe un allié vivant au vocabulaire des loups (loup, loup-garou, garou, meute, crocs, dévorer, croquer, égorger) est refusée, ou à une décision de nuit (« hier soir, Baptiste **voulait** Sarah », « nous chassons ensemble la nuit », « il hésitait pendant la nuit »). Un pronom en tête de phrase reprend l'allié nommé juste avant (« Baptiste ? Lui aussi est un loup. »). Les pseudos des alliés viennent du contexte (`known_wolf_ids`). |
| Accuser reste permis | `agents/provider.py` | Pas un aveu : une accusation ou un doute (« je pense », « je soupçonne », « peut-être », une question), les loups désignés à la troisième personne (« trouver les loups »), une négation (« Baptiste n'est pas un loup », « il n'a rien d'un loup »), une hypothèse (« si Baptiste était un loup »), une comparaison (« parle comme un loup »), les expressions courantes (« faim de loup », « la meute se cache parmi nous »). La nuit connue de tous ne compte pas comme une décision de loup : le vote (« hier soir, Baptiste voulait voter contre Paul ») et l'attaque à la troisième personne (« les loups ont attaqué cette nuit »). Accuser ou défendre son allié reste un choix de jeu (FON-09). |
| Filtre, tournures générales | `agents/provider.py` | « nous, les deux loups », « nous sommes deux loups », « les loups, c'est Baptiste et moi », « partenaire de chasse », « coéquipier loup », « frère de meute », « mon binôme », « est aussi un loup (ou un garou), tout comme moi », et ce que seul un loup a fait la nuit : « je t'avais ciblée cette nuit », « j'ai dévoré Sarah », « je l'ai croquée », « on a égorgé Paul », « ma proie », « nos crocs », « notre cible de cette nuit ». Elles priment sur l'exemption des accusations : un « je pense » n'excuse pas un aveu de complicité. |
| Tests | `tests/agents/test_wolf_secret.py` | Les 13 fuites de la preuve, 2 variantes et 16 autres formulations courantes (pronom, synonymes, actions de nuit) ; 31 messages légitimes d'un loup qui cite son allié, dont les expressions courantes et la nuit connue de tous ; règles limitées au véritable allié ; filtre du débat branché sur l'allié vivant. |

**Cohérence du jeu.** Le loup IA connaît toujours son allié et peut l'accuser, le défendre, voter avec lui ou parler de la nuit vue par le village (« cette nuit, Ines est morte »). Seule la complicité avouée est refusée, avec la seconde chance déjà prévue par FON-02.

**Tests.**
- 986 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff check` sans remarque.
- Preuve `fon02_paraphrases.py` (contre-audit) : 2 fuites filtrées sur 13 avant, 13 sur 13 après, en passant le pseudo de l'allié.
- Fausses alertes sur un échantillon de 18 messages réalistes d'un loup qui cite son allié : 0. Une première version en déclenchait 5, toutes corrigées :
  - 2 sur la nuit vue par le village (« Hier soir Paul est mort, Baptiste avait raison… ») : la règle de nuit demande maintenant une décision de loup ;
  - 3 sur la défense de l'allié (négation, hypothèse).
- Preuves rejouées sans changement : `agents_sorties_non_controlees.py`, `fon09_regles_revelation.py`.

**Relecture : autres formulations courantes.** Les 13 phrases de la preuve ne suffisent pas à juger un filtre à base de tournures. Trois échantillons supplémentaires, regroupés par famille (pronom, binôme, synonymes, actions de nuit au singulier ; expressions courantes, vote du soir, nuit vue par le village) :

| Échantillon | Rôle | Aveux détectés | Fausses alertes |
|---|---|---|---|
| Travail (26 aveux, 28 messages légitimes) | réglage du filtre | 11 → 26 | 4 → 0 |
| Contrôle (16 et 16), écrit après le réglage | mesure, puis réglage | 16 | 3 → 0 |
| Seconde mesure (11 et 11), écrite ensuite | mesure seule | 9 | 0 |

Les 3 fausses alertes du contrôle (« il n'a rien d'un loup », « les loups ont attaqué cette nuit, Baptiste », « parle comme un loup ») ont révélé des familles oubliées, corrigées ensuite. Les deux aveux de la seconde mesure qui passent encore figurent dans les limites. Les cas représentatifs de chaque famille sont dans les tests.

**Limites connues.**
- Le filtre reste une liste de tournures : un aveu formulé autrement (« Baptiste partage mon secret, vous voyez ce que je veux dire ») peut passer. La consigne du prompt reste la première protection, et un modèle de modération ([SEC-14](../RAPPORT_CONTRE_AUDIT.md#sec-14)) pourrait compléter.
- Une négation ou une question dans la phrase de l'aveu l'exempte (« Baptiste est aussi un loup, ne le répétez pas ») : c'est le prix pour laisser un loup défendre son allié.
- L'analyse se fait phrase par phrase : un aveu coupé par une question (« Les loups ? Baptiste et moi, voilà. ») ou seulement allusif (« cette nuit il a failli nous échapper ») passe.
- Le vote public exempte la règle de nuit : « Hier soir, Baptiste voulait voter Paul » est permis, et donc aussi un aveu qui mêlerait la nuit et le vote dans la même phrase.
- La preuve `fon02_paraphrases.py` appelle le filtre sans pseudo d'allié : une fois fusionnée, elle doit passer `allies=["Baptiste"]` pour refléter le jeu réel.

### `fix(FON-17): keep the wolf vote when its message leaks`

**Problème.** Le filtre anti-fuite des loups (FON-02) s'appliquait au débat **et** au vote ([FON-17](../RAPPORT_CONTRE_AUDIT.md#fon-17)). Or le message d'un vote n'est jamais publié : `collect_votes` (`engine/day.py`) ne garde que l'action. Un loup IA qui votait correctement, mais dont le message était jugé révélateur, était donc relancé pour rien : un appel et jusqu'à 20 s de plus. Et si la relance échouait (fournisseur en panne, budget atteint, JSON invalide), l'exception faisait renvoyer `None` : le vote valide de la première réponse était perdu, et le moteur en tirait un au sort.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Phase filtrée | `agents/provider.py` | `PUBLIC_DEBATE_PHASE` : seul le débat publie les messages. Pendant le vote, un message révélateur est écarté par précaution, sans relance. |
| Relance qui échoue | `agents/provider.py` | Nouvelle méthode `_without_wolf_leak` : si la relance lève une erreur de fournisseur, de budget ou de format, on garde la première réponse sans son message (avec un journal), au lieu de tout perdre. Si la relance fuit encore, on garde sa réponse sans message, comme avant. |
| Tests | `tests/agents/test_wolf_secret.py` | Le faux modèle peut renvoyer une exception ou un texte brut ; l'ancien test qui imposait 2 appels pendant le vote verrouillait le défaut : il vérifie maintenant le débat. |

**Cohérence du jeu.** Rien ne change pour le joueur pendant le débat : un message révélateur n'est toujours jamais publié, et l'IA a toujours une seconde chance de parler. Pendant le vote, le vote d'un loup IA compte désormais au lieu d'être tiré au sort, ce qui évite un « (vote par défaut) » trompeur dans l'annonce (IA-01).

**Tests.**
- 923 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff` sans remarque.
- Nouveaux tests :
  - vote : un seul appel, vote gardé, message écarté ;
  - débat : relance en échec (panne, budget, JSON invalide), première réponse gardée sans message ;
  - moteur : dans `collect_votes`, le vote du loup compte et n'apparaît pas dans les votes par défaut (scénario du contre-audit).
- Sur le code précédent, ces nouveaux tests échouent ; tous passent après.
- Preuves rejouées sans changement : `agents_sorties_non_controlees.py` (fuites non publiées), `cout01_debat_sans_plafond.py` (10 appels).

**Relecture.**
- Vérifié dans le moteur : seuls le débat (`_take_turn`) et la concertation des loups la nuit publient un message ; jamais le vote.
- Les noms de phase étaient écrits en dur (`"jour_debat"`, `"jour_vote"`) : ils viennent maintenant de l'énumération `Phase` du moteur, pour que le filtre ne cesse pas de s'appliquer en silence si une valeur change.
- Le test de relance en échec vérifie aussi que l'incident est journalisé.

**Limites connues.** Le message d'un vote reste généré par le modèle, puis ignoré : quelques dizaines de jetons par vote. Le supprimer demanderait de changer le contrat de réponse, pour un gain faible.

### `fix(RGPD-07): never commit the player pseudo`

**Problème.** Depuis FON-03, `_resolve_target` journalisait la cible brute écrite par une IA, par exemple « Cible « Zoé Martinez » de Sarah ramenée à l'identifiant human ». Quand une IA désigne le joueur par son pseudo, cas fréquent, ce pseudo partait dans les journaux de l'hébergeur ([RGPD-07](../RAPPORT_CONTRE_AUDIT.md#rgpd-07)). La page de confidentialité promet pourtant des journaux « sans pseudo, message ni adresse IP ». Par ailleurs, les avertissements anti-fuite des loups nommaient le joueur par `_player_names.get(player_id)`, qui aurait donné le pseudo si l'identifiant avait été `human`.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Cible ramenée à l'identifiant | `agents/provider.py` | Le texte de la cible n'est plus journalisé. Le journal dit seulement comment elle était écrite (« par pseudo », « par un identifiant mal écrit », « par identifiant et pseudo »), ce qui suffit à mesurer l'écart à la consigne : « Cible de ia_1 (Ines) donnée par pseudo, ramenée à l'identifiant human ». |
| Désignation des joueurs | `agents/provider.py` | Nouvelle méthode `_who` : identifiant, suivi du prénom seulement pour un personnage IA ; jamais le pseudo de l'humain. Utilisée par les trois journaux de l'adaptateur. |

**Tests.**
- 918 tests `pytest`, verts en local et dans les conditions de la CI ; `ruff` sans remarque.
- Nouveau fichier `tests/agents/test_logs_privacy.py` :
  - trois parties complètes (humain villageois, loup, sorcière) avec un faux modèle qui écrit le pseudo partout : messages, cibles de vote et de nuit, aveu de loup, réponse entourée de texte. Aucun journal ne contient le pseudo, sous aucune forme, y compris normalisée (sans accent ni casse, comme dans la conversion des cibles). Le test vérifie d'abord que les trois chemins qui journalisent (cible ramenée, fuite refusée, réponse extraite) ont bien été parcourus ;
  - texte exact du journal de cible ramenée.
- Sur le code précédent, ces deux tests échouent : 13 lignes de journal contenaient le pseudo sur les trois parties.
- Contre-épreuve : un journal qui écrirait la forme normalisée du pseudo (« zoe martinez ») fait aussi échouer le test.
- La conversion des cibles (FON-03) ne change pas : les tests existants et la preuve `agents_sorties_non_controlees.py` donnent le même résultat.

**Relecture.** Autres sorties vérifiées : aucun `print` dans l'application ; les exceptions qui contiennent la cible (`ActionInvalid`, `ResponseParseError`) sont rattrapées sans être journalisées ; les journaux de la session et des fournisseurs ne contiennent que l'identifiant de partie, des noms de modèles et des compteurs. La première version du test ne cherchait que la forme exacte du pseudo : elle est complétée par les formes normalisées.

**Limites connues.**
- **Journal d'accès de Daphne** : il écrit l'adresse de chaque requête, mais sans `--proxy-headers` c'est celle du proxy de Render, pas celle du visiteur. Si cette option était activée un jour, le journal contiendrait l'adresse des joueurs : à déclarer alors sur la page de confidentialité. La correction de SEC-10 (P1), qui lit l'adresse dans l'application, ne change rien à ce journal.
- **Tracebacks** : `logger.exception` écrit la pile d'appels d'une erreur inattendue, sans valeurs de variables. Le message d'une exception pourrait en théorie contenir une donnée ; aucun chemin connu ne le fait, et le test de bout en bout n'en trouve pas.

### `fix(QUAL-20a): isolate tests from local .env and default OpenRouter models`

**Problème.** La CI était rouge depuis le 9 décembre : 3 tests de COUT-05 passaient en local et échouaient en CI ([QUAL-20](../RAPPORT_CONTRE_AUDIT.md#qual-20)). Il y avait deux causes :
- `config/settings.py` chargeait le `.env` du poste **y compris pendant les tests**. En local, `.env` définit `OPENROUTER_MODELS` ; en CI, il n'y a pas de `.env`.
- `OpenRouterClient` n'avait aucun modèle par défaut. Sans `OPENROUTER_MODELS`, une clé OpenRouter seule ne servait à rien, et `game.E002` affirmait à tort que « les clés sont vides ».

Plus largement, le résultat de la suite dépendait du poste : clés, modèles, `FAKE_AI`, et toute autre variable du `.env`. Un test qui construisait un vrai client pouvait même trouver les vraies clés.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Lecture du `.env` | `config/settings.py` | `.env` n'est lu que si `DJANGO_DOTENV` ne vaut pas `0`. Le développement local ne change pas. |
| Réglages de test | `config/settings_test.py` | `DJANGO_DOTENV=0` ; clés et listes de modèles des fournisseurs retirées de l'environnement (aucun test ne peut appeler un vrai fournisseur) ; `FAKE_AI=1` fixé dans l'environnement, comme en CI, pour que les process lancés par les tests le voient aussi. |
| Tests des réglages de production | `tests/test_settings.py` | Une seule fonction, `subprocess_env`, construit l'environnement des process neufs : sans variables `DJANGO_*` et sans `.env` (`DJANGO_DOTENV=0`). |
| Modèles OpenRouter | `agents/client.py` | `OpenRouterClient.DEFAULT_MODELS` : les deux modèles de `render.yaml` et `.env.example`. Une clé seule active le secours, comme pour Groq. |
| Raison explicite | `agents/client.py` | Nouvelle propriété `missing_configuration` : « GROQ_API_KEY vide » ou « aucun modèle utilisable dans OPENROUTER_MODELS » (par exemple quand seuls des routeurs refusés par RGPD-03 sont configurés). `configured` s'appuie dessus ; l'erreur levée sans clé la reprend. |
| Contrôles système | `game/checks.py` | `game.W001` et `game.E002` nomment ce qui manque, fournisseur par fournisseur : « Aucun fournisseur d'IA utilisable (Groq : GROQ_API_KEY vide ; OpenRouter : OPENROUTER_API_KEY vide). » |
| Journal | `game/providers.py` | Même message quand une partie est lancée sans fournisseur. |
| Documentation | `.env.example`, `README.md` | Une liste OpenRouter vide prend les modèles par défaut. |
| Tests | `game/tests/test_providers.py`, `tests/agents/test_client.py` | Les tests fixent eux-mêmes clés **et** listes de modèles (`provider_env`). L'ancien test qui imposait une liste vide sans `OPENROUTER_MODELS` verrouillait la cause du défaut : il vérifie maintenant les modèles par défaut. |

**Pourquoi cette solution.**
- **Corriger seulement les 3 tests** les aurait fait passer, mais un prochain test dépendant du `.env` aurait recassé la CI. Isoler les réglages de test traite la cause.
- **Les modèles OpenRouter par défaut** corrigent le défaut de fond. Une configuration valide (une clé seule) était refusée sans explication.
- **Le `.env` reste lu en développement** : seul le lancement des tests change.

**Tests.**
- 916 tests `pytest`, tous verts, dans quatre conditions :
  - en local, avec le vrai `.env` ;
  - dans les conditions exactes de la CI (export propre sans `.env`, `FAKE_AI=1`), trois exécutions de suite ;
  - sans `FAKE_AI` dans le shell ;
  - avec un `.env` piégeux (`DJANGO_SECRET_KEY`, `DJANGO_DEBUG=1`, clé Groq factice, `FAKE_AI=0`, durée de débat modifiée).
- `ruff check .` sans remarque, aucune migration manquante.
- Nouveaux tests :
  - `tests/test_test_settings.py` : `.env` jamais lu avec `config.settings_test` (vérifié dans un process neuf, sans dépendre de l'existence d'un `.env`), toujours lu en développement, désactivable par `DJANGO_DOTENV=0` ; aucune clé ni liste de modèles visible des tests ; `FAKE_AI` actif ; process neufs des tests de réglages sans `.env` ;
  - raison explicite pour chaque cas (clé absente, vide, aucun modèle, routeurs seuls) ;
  - clé seule suffisante pour Groq et OpenRouter ;
  - modèles par défaut identiques à `render.yaml` et `.env.example` ;
  - messages exacts de `game.E002` et du journal.
- 14 des nouveaux tests échouent sur le code précédent ; tous passent après.
- Preuves rejouées sans changement : `verifications_complementaires.py` (COUT-05 : 0 requête sans clé), `perf01_latence_pire_cas.py`, `agents_sorties_non_controlees.py`.
- `check --deploy --fail-level ERROR` réel : sans clé, `game.E002` avec le nouveau message ; avec seulement `OPENROUTER_API_KEY`, aucune erreur.

**Relecture.** La première version isolait les tests du `.env`, mais pas les process neufs lancés par `tests/test_settings.py`. Ceux-ci retirent les variables `DJANGO_*`, donc aussi `DJANGO_DOTENV`, et relisaient le `.env` du poste. Avec une `DJANGO_SECRET_KEY` dans son `.env`, cas courant en local, un développeur voyait échouer `test_production_refuses_to_start_without_secret_key`. Corrigé par `subprocess_env`, et vérifié avec un `.env` piégeux.

**Limites connues.**
- **Reste de QUAL-20, traité par les autres blocs :**
  - test instable `LoggingTests::test_automatic_abandon_reason_is_logged` et 3 erreurs `ruff` des tests de P1 (QUAL-20 b) ;
  - `test_check_deploy_has_no_security_warning` (QUAL-20 c) : il ne dépend plus du shell, puisque les réglages de test fixent `FAKE_AI`. Il reste à le rendre explicite (`FAKE_AI` ou une clé dans `PRODUCTION_ENV`), pour qu'il ne dépende pas des réglages de test.
- **CI obligatoire avant fusion** : c'est un réglage du dépôt sur GitHub (règle de protection des branches `main` et `dev`, statut « Tests et linter » requis), pas un fichier. Il doit être activé par un·e administrateur·rice du dépôt.
