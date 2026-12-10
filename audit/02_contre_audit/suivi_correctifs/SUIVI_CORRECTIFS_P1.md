# Suivi des correctifs P1 — contre-audit

Ce document complète [`RAPPORT_CONTRE_AUDIT.md`](../RAPPORT_CONTRE_AUDIT.md) et [`REPARTITION_TACHES.md`](../REPARTITION_TACHES.md) pour le bloc P1 (session de jeu, limite par IP, temps réel) :

1. les **correctifs à ajouter** au plan, apparus pendant la reprise ;
2. le **changelog** : pour chaque commit, ce qui a changé, pourquoi, et comment c'est vérifié.

---

## 1. Correctifs à ajouter (à traiter après le reste)

| ID | Bloc | Niveau proposé | Catégorie | Constat | Recommandation | Correctif déjà prévu | Estimation | Origine |
|---|---|---|---|---|---|---|---|---|
| FON-22 | P1 | 🔵 Mineure | Fonctionnel (interface) | Un joueur qui perd sa connexion plus longtemps que `IDLE_ABANDON_S` (30 s : téléphone en veille, tunnel) voit sa partie abandonnée. À son retour, la page essaie de se reconnecter sans fin. | Après un échec de reconnexion, demander au serveur si la partie existe encore, et sinon revenir à l'accueil avec un message. | **Corrigé**, voir le changelog | 30 min | Vérification de FON-13 (10 déc. 2026) |

L'identifiant et le niveau sont des propositions, à valider avec l'équipe.

---

## 2. Changelog

Les commits sont listés du plus récent au plus ancien. Chaque entrée reprend le message de commit, puis le détail.

### `fix(FON-11): afficher la phase de la sorcière sans retard quand elle n'a plus de potion`

**Problème** ([FON-11](../RAPPORT_CONTRE_AUDIT.md#fon-11), complément au correctif de P3 `2fc32f5`). La phase a maintenant une durée fixe dans le moteur. Mais une sorcière sans potion n'est pas appelée, donc rien ne signalait le changement de phase : « Nuit — la sorcière » s'affichait jusqu'à une seconde en retard, ce qui révélait encore qu'elle n'avait plus rien.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Diffusion | `game/session.py` | L'attente de la phase de la sorcière signale d'abord le changement d'état. Un abandon l'interrompt toujours. |
| Tests | `game/tests/test_hidden_information.py`, `game/tests/test_session.py` | Le test « sorcière sans potion » n'est plus un échec attendu. Il utilise la même attente que le serveur. |
| Preuve | `audit/preuves/scripts/fon11_duree_phase_sorciere.py` | Mesure ce que la session diffuse, et non plus les seuls appels de la sorcière, qui ignoraient la durée fixe. |

**Preuve rejouée sur trois versions** (appel d'IA de 0,3 s, phase de 1,5 s), durée d'affichage avec deux, une et zéro potion :

| Version | Deux | Une | Zéro | Verdict |
|---|---|---|---|---|
| Avant P3 (`44de767`) | 0,60 s | 0,30 s | 0 s | Faille confirmée |
| Correctif P3 seul (`ff90367`) | 1,40 s | 1,50 s | 0,70 s | Faille confirmée |
| Avec ce commit | 1,50 s | 1,40 s | 1,50 s | Non reproduit |

**Limites.** Il reste un écart de 0,1 s au plus, dû au regroupement des envois. Et des appels d'IA plus longs que `WITCH_PHASE_S` (12 s) restent perceptibles, comme indiqué dans `config/settings.py`.

---

### `fix(FON-22): revenir à l'accueil quand la partie n'existe plus après une coupure`

**Problème** (FON-22, section 1). Le serveur refuse la connexion d'une partie disparue avant de l'accepter. Le navigateur reçoit alors le code 1006, le même que pour une coupure réseau, et réessaie sans fin. Même chose après un redémarrage du serveur.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Reconnexion | `game/static/game/play.js` | Quand une connexion échoue dès l'ouverture, la page interroge `/jouer/`, qui redirige si la partie n'existe plus : retour à l'accueil avec `?erreur=perdue`. Serveur injoignable : elle continue d'essayer. |
| Message | `game/templates/game/home.html` | « Ta partie n'existe plus : ta connexion a été coupée trop longtemps, ou le serveur a redémarré. » |

**Alternative écartée.** Accepter la connexion puis la fermer avec un code : il faudrait ouvrir un WebSocket à des visiteurs qui n'ont pas de partie, ce que SEC-01 refuse.

**Tests.**
- 2 tests dans `game/tests/test_cut_reason.py`.
- Dans Chromium : longue coupure (retour à l'accueil), coupure courte (la partie reprend), serveur arrêté (la page attend), serveur redémarré (retour à l'accueil).

---

### `fix(FON-13): expliquer sur l'accueil pourquoi la partie a été coupée`

**Commit.** `c04076a`, poussé par erreur avec le message de QUAL-29a.

**Problème** ([FON-13](../RAPPORT_CONTRE_AUDIT.md#fon-13)). Une partie coupée par le serveur (joueur inactif, durée maximale, effacement après la fin) renvoyait à l'accueil sans explication.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Raison | `game/session.py` | Un code de fermeture par raison (4410, 4411, 4412). La session retient l'identifiant et le code de la dernière partie coupée, sans donnée personnelle. |
| Transmission | `game/consumers.py` | L'onglet est fermé avec ce code. Il est lu dans la session : un état resté en file ne peut pas faire perdre la raison. |
| Affichage | `game/static/game/play.js`, `game/templates/game/home.html` | Redirection vers `?erreur=inactif`, `duree` ou `effacee`, avec un message pour chacun. |

Un abandon volontaire ou une partie relancée gardent le code 4403, sans message.

**Tests.**
- 7 tests dans `game/tests/test_cut_reason.py`, dont un qui compare les codes du serveur et ceux de `play.js`.
- Les trois coupures jouées dans Chromium : bon message, aucune erreur JavaScript.

**Coordination.** `play.js` est aussi modifié par P3 (QUAL-26, `renderLog`) : fusionner après P3, comme prévu par la répartition.

---

### `fix(QUAL-29a): isoler les compteurs d'IA et l'identifiant de journal de chaque partie`

**Problème** ([QUAL-29](../RAPPORT_CONTRE_AUDIT.md#qual-29), sous-tâche a).
- Si une ancienne partie plantait après le lancement d'une nouvelle, le journal d'erreur donnait l'identifiant de la nouvelle.
- `reset()` remplaçait les compteurs d'IA, et leur verrou, sans prendre ce verrou : un appel en retard pouvait être compté dans la partie suivante.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Journal | `game/session.py` | L'identifiant de partie est capturé au lancement du thread et passé à `_run`. |
| Compteurs | `game/session.py` | Un seul verrou, créé une fois pour toutes, protège les compteurs et le changement de partie (`_new_generation`). L'appel est préparé avant le verrou, puis vérifié et ajouté dessous. |

**Tests.**
- 3 nouveaux tests dans `game/tests/test_session.py` : plantage tardif d'une ancienne partie, appel dépassé par une nouvelle partie, changement de partie impossible pendant l'ajout d'un appel. Les deux premiers échouent sur l'ancien code.
- `revue/stats_race.py` : 1 234 jetons de l'ancienne partie comptés dans la nouvelle avant, 0 après.
- Charge : 1,4 million d'appels pendant 851 changements de partie, aucun mélange ni blocage.

---

### `add corretion RGPD-06`

**Problème** ([RGPD-06](../RAPPORT_CONTRE_AUDIT.md#rgpd-06)). L'adresse IP, annoncée « 1 heure en mémoire », restait jusqu'au redémarrage si le visiteur ne revenait pas. La limite était aussi vérifiée puis enregistrée en deux temps : des lancements simultanés pouvaient la dépasser.

**Changements.**

| Zone | Fichiers | Changement |
|---|---|---|
| Effacement | `game/session.py` | `StartLimiter` efface toutes les adresses expirées à chaque appel. Un minuteur le fait aussi sans nouvelle visite. |
| Limite | `game/session.py`, `game/views.py` | `reserve()` vérifie et compte d'un seul geste ; `release()` annule si la partie n'est pas lancée. |

**Pourquoi un minuteur.** En nettoyant seulement à chaque appel, la dernière adresse resterait tant que personne ne vient. Le cache de Django a le même défaut : une entrée expirée reste en mémoire (vérifié).

**Tests.**
- 7 tests dans `game/tests/test_start_limiter.py` : horloge simulée, vrai minuteur avec une fenêtre courte, 8 lancements simultanés (3 acceptés, 5 refusés), lancement en erreur non compté.
- `rgpd_interface/ip_retention.py` : 2 adresses en mémoire 3 h après avant, 1 après (celle qui vient d'arriver).

**Limites connues.**
- [SEC-10](../RAPPORT_CONTRE_AUDIT.md#sec-10) reste ouvert : derrière Render, l'adresse comptée est toujours celle du proxy.
- `allowed()` et `record()` ne servent plus au jeu. Elles sont gardées pour que `ip_retention.py` reste rejouable.

---

### `add corretion QUAL-20b`

**Problème** ([QUAL-20](../RAPPORT_CONTRE_AUDIT.md#qual-20), sous-tâche b). `LoggingTests::test_automatic_abandon_reason_is_logged` échouait de temps en temps : avec un rôle tiré au sort, l'humain pouvait mourir et la partie finir avant l'abandon attendu.

**Changements.** Rôle imposé (loup, toujours sollicité la première nuit) dans ce test. Même correction dans `test_abandon_is_logged_with_its_reason_and_no_personal_data`, qui n'était pas cité par le rapport mais avait le même défaut sur une machine chargée.

**Mesures.** Premier test : 5 échecs sur 100 avant, 0 sur 300 après. Second test, processeur surchargé : 9 échecs sur 300 avant, 0 sur 300 après.

---

### `add fichier manquan`

**Objet** ([QUAL-22](../RAPPORT_CONTRE_AUDIT.md#qual-22), sous-tâche a). Reprendre de `contre_audit_alex` les fichiers absents de `dev` : 5 fichiers de tests, preuves SEC-10, SEC-11 et FON-11, suivi P1 du premier tour, scripts du contre-audit.

**Changements associés.**
- 3 erreurs `ruff` corrigées dans les tests repris (QUAL-20 b).
- `sec11_pseudo_antislash.py` applique la vraie règle de l'accueil. Son verdict porte sur le défaut qui reste dans `agents/provider.py`, puisque l'accueil refuse ce pseudo depuis SEC-04.
- Les 3 preuves sont ajoutées à `run_all.sh`.
- Liens mis à jour après le rangement du dossier `audit/`.

**Écart avec la répartition.** Les fichiers ont été copiés, la branche n'a pas été fusionnée : les anciens rapports séparés, remplacés par le rapport commun, ne reviennent pas dans `dev`.

**QUAL-23 a** devient sans objet : la ligne à corriger dans `REPARTITION_TACHES.md` n'existait que sur `contre_audit_alex`.
