# Répartition des corrections — contre-audit

Basée sur [`RAPPORT_CONTRE_AUDIT.md`](RAPPORT_CONTRE_AUDIT.md) : 40 constats, environ 28 h 45 d'effort.

**Règles de répartition**, par ordre de priorité :
1. **Qui a introduit un défaut le corrige.** Un constat qui vient d'un correctif des jours 2 et 3 (régression, correction incomplète, test fragile) revient à l'auteur·e de ce correctif, même s'il touche des fichiers d'un autre bloc. Quand un constat mélange plusieurs origines, il est découpé en sous-tâches, chacune attribuée à son auteur·e (par exemple QUAL-20 a, b et c).
2. **Le déploiement est à part.** Il ne fait partie d'aucun bloc et passe en tout dernier, une fois les quatre blocs fusionnés (section D).
3. **Les constats sans auteur·e** (défauts présents dans le commit audité) vont au bloc qui possède déjà les fichiers concernés, pour limiter les conflits.
4. **L'équilibre de charge** vient en dernier : le bloc P2 est plus chargé, parce qu'il a introduit le plus de défauts.

| | Responsable | Rôle | Fichiers principaux | Charge |
|---|---|---|---|---|
| **P1** | Alexandre | Session de jeu, limite par IP, temps réel | `game/session.py`, `game/views.py` (limite par IP), `game/consumers.py`, preuves et tests de P1 | 6 h 55 |
| **P2** | Flora | Agents IA, coûts, CI | `agents/`, `engine/day.py`, `game/tests/test_providers.py`, `config/settings_test.py` | 8 h 50 |
| **P3** | Hazel | Conformité, interface, prompts, règles | `game/templates/`, `game/static/`, `game/styles/`, `engine/engine.py`, `engine/night.py`, `agents/prompts.py`, `agents/moderation.py` | 6 h 25 |
| **P4** | Edilene | Sécurité, configuration, outillage, exploitation | `config/`, `monitoring/`, `render.yaml`, `.github/`, `game/views.py` (pseudos), README, `docs/` | 6 h 20 |
| **D** | Toute l'équipe | Déploiement de la version corrigée | Dashboard Render | 30 min + décision |

Les charges suivent les estimations du rapport ; les sous-tâches sont estimées à part.

---

## P1 — Session de jeu, limite par IP, temps réel (Alexandre, 6 h 55)

| Ordre | ID | Niveau | Tâche | Origine | Effort |
|---|---|---|---|---|---|
| 1 | [QUAL-20](RAPPORT_CONTRE_AUDIT.md#qual-20) b | 🟣 | Stabiliser `LoggingTests::test_automatic_abandon_reason_is_logged` (imposer `human_role`) ; corriger les 3 erreurs `ruff` des tests de P1 avant leur fusion | QUAL-01, tests de P1 | 15 min |
| 2 | [QUAL-22](RAPPORT_CONTRE_AUDIT.md#qual-22) a | 🔵 | Fusionner dans `dev` la branche `contre_audit_alex` (`4a4a6c4`, `41c3240`) : 5 fichiers de tests, preuves SEC-10, SEC-11 et FON-11, `SUIVI_CORRECTIFS_P1.md` (à placer dans `01_audit_initial/suivi_correctifs/`), scripts du contre-audit de Hazel et d'Alexandre. Corriger la vérification d'accueil de `sec11_pseudo_antislash.py` ; ajouter les 3 preuves à `run_all.sh` | Travail de P1 non fusionné | 30 min |
| 3 | [SEC-10](RAPPORT_CONTRE_AUDIT.md#sec-10) | 🔴 | Identifier le vrai visiteur derrière Cloudflare et Render, **après la mesure des en-têtes** (voir coordination) | Régression de SEC-02 | 1 h + mesure |
| 4 | [RGPD-06](RAPPORT_CONTRE_AUDIT.md#rgpd-06) | 🟣 | Purger toutes les adresses IP expirées ; rendre atomiques la vérification et l'enregistrement | SEC-02 | 30 min |
| 5 | [SEC-12](RAPPORT_CONTRE_AUDIT.md#sec-12) | 🔵 | Limite de parties par visiteur fixée par le studio ; réglages de SEC-02 lus dans l'environnement (partie de [QUAL-27](RAPPORT_CONTRE_AUDIT.md#qual-27)) | SEC-02 | 15 min + décision |
| 6 | [FON-13](RAPPORT_CONTRE_AUDIT.md#fon-13) | 🔵 | Transmettre la raison d'une coupure automatique et l'afficher sur l'accueil | SEC-02 | 45 min |
| 7 | [QUAL-21](RAPPORT_CONTRE_AUDIT.md#qual-21) | 🔵 | `LOGGING` explicite ; journaliser chaque échec de fournisseur, sans contenu | QUAL-01 incomplet | 45 min |
| 8 | [QUAL-29](RAPPORT_CONTRE_AUDIT.md#qual-29) a | ⚪ | Identifiant de partie capturé au lancement du thread ; compteurs d'IA mis à jour sous le verrou du changement de partie | QUAL-01, FON-01 | 20 min |
| 9 | [FON-19](RAPPORT_CONTRE_AUDIT.md#fon-19) | 🔵 | Borner aussi le tour d'une IA par le temps de débat restant | FON-04 incomplet | 30 min |
| 10 | [FON-21](RAPPORT_CONTRE_AUDIT.md#fon-21) | 🟠 | File d'attente et durée maximale plus courte (option 1), ou cadrage du multi-parties (option 2) | Constat d'origine (QUAL-02) | 2 h + décision |
| 11 | [QUAL-23](RAPPORT_CONTRE_AUDIT.md#qual-23) a | ⚪ | Corriger la ligne 5 de `01_audit_initial/REPARTITION_TACHES.md` | Branche de P1 | 5 min |

**Coordination**
- **SEC-10 demande une mesure en production avant le code.** Le déploiement passant en dernier, déployer la branche sur un **service Render de test**, non public, avec une route de diagnostic temporaire qui renvoie les en-têtes reçus. Supprimer ce service ensuite.
- FON-19 modifie l'échéance du tour d'IA, que P2 refond pour PERF-02 : passer **après** PERF-02.
- QUAL-21 touche `config/settings.py` (P4) et `agents/client.py` (P2) : se prévenir, et passer après SEC-18 (P4) et PERF-02 (P2).

---

## P2 — Agents IA, coûts, CI (Flora, 8 h 50)

| Ordre | ID | Niveau | Tâche | Origine | Effort |
|---|---|---|---|---|---|
| 1 | [QUAL-20](RAPPORT_CONTRE_AUDIT.md#qual-20) a | 🟣 | CI verte : fixer `OPENROUTER_MODELS` et `GROQ_MODELS` dans les tests de COUT-05 ; ne plus charger `.env` avec les réglages de test ; modèles OpenRouter par défaut ; message de `game.E002` qui nomme la variable manquante ; CI obligatoire avant fusion | COUT-05 | 45 min |
| 2 | [RGPD-07](RAPPORT_CONTRE_AUDIT.md#rgpd-07) | 🟣 | Ne journaliser que l'identifiant de la cible ; test qui interdit tout pseudo dans les journaux | FON-03 | 15 min |
| 3 | [FON-17](RAPPORT_CONTRE_AUDIT.md#fon-17) | 🔵 | Filtre anti-fuite seulement pendant le débat ; garder l'action si la relance échoue | FON-02 | 15 min |
| 4 | [FON-16](RAPPORT_CONTRE_AUDIT.md#fon-16) | 🔵 | Ne plus rappeler le nom de l'allié dans le prompt de jour, ou filtrer sa dénonciation | FON-02 | 45 min |
| 5 | [PERF-02](RAPPORT_CONTRE_AUDIT.md#perf-02) | 🔵 | Échéance par tour, partagée entre les relances ; délai total par requête HTTP | PERF-01 | 1 h |
| 6 | [COUT-06](RAPPORT_CONTRE_AUDIT.md#cout-06) | 🟠 | Budget quotidien global, message sur l'accueil, suivi des en-têtes de quota | COUT-01 (constat ajouté par P2) | 2 h + décision |
| 7 | [COUT-07](RAPPORT_CONTRE_AUDIT.md#cout-07) | ⚪ | Compter une estimation quand `usage` manque | COUT-01 | 30 min |
| 8 | [FON-20](RAPPORT_CONTRE_AUDIT.md#fon-20) | ⚪ | Ne pas prendre un JSON cité pour la réponse ; tronquer après le remplacement des identifiants | FON-05, COUT-02 | 40 min |
| 9 | [SEC-11](RAPPORT_CONTRE_AUDIT.md#sec-11) | 🔵 | Remplacement littéral du pseudo ; lever les échecs attendus | Constat d'origine (fichier de P2) | 15 min |
| 10 | [FON-14](RAPPORT_CONTRE_AUDIT.md#fon-14) | 🔵 | Identifiants neutres et mélangés dans les prompts ; consigne ; test | Constat d'origine (fichiers de P2) | 1 h |
| 11 | [QUAL-22](RAPPORT_CONTRE_AUDIT.md#qual-22) b | 🔵 | Campagne de mutation (script du premier audit) : contrôle sans mutant, `.env` exclu, nettoyage `try/finally` ; test qui tue M04 réécrit ; corriger les mesures de COUT-01 et COUT-03 dans `01_audit_initial/suivi_correctifs/SUIVI_CORRECTIFS_P2.md` | Premier audit, COUT-03 | 45 min |
| 12 | [QUAL-29](RAPPORT_CONTRE_AUDIT.md#qual-29) b | ⚪ | Une seule déclaration de `logger` ; avertissement à la place des `except Exception: pass` de `agents/client.py` | FON-02 (doublon), fichier de P2 | 15 min |
| 13 | [FON-15](RAPPORT_CONTRE_AUDIT.md#fon-15) b | ⚪ | Lever l'ambiguïté de « tour » dans la pastille du débat | COUT-01 | 10 min |
| 14 | [RGPD-08](RAPPORT_CONTRE_AUDIT.md#rgpd-08) b | 🔵 | Déclarer le `sessionStorage` du bandeau de budget sur la page de confidentialité | COUT-01 | 10 min |
| 15 | [QUAL-23](RAPPORT_CONTRE_AUDIT.md#qual-23) b | ⚪ | Replacer le commentaire de `FAKE_AI` dans `config/settings.py` | COUT-05 | 5 min |

**Coordination**
- **QUAL-20 a passe en tout premier** : tant que la CI est rouge, aucune pull request des autres blocs n'est vérifiée. QUAL-20 b (P1) et QUAL-20 c (P4) suivent dans la foulée.
- `agents/provider.py` n'est modifié que par P2, à une exception près : la ligne « ton allié loup » (FON-12, P3), à faire après les tâches 2 à 4 et 9 à 10 de P2.
- FON-14 et FON-12 (P3) touchent tous deux `agents/prompts.py` : P2 d'abord.
- RGPD-08 b touche la page de confidentialité, que P3 modifie : passer après RGPD-08 a.

---

## P3 — Conformité, interface, prompts, règles (Hazel, 6 h 25)

| Ordre | ID | Niveau | Tâche | Origine | Effort |
|---|---|---|---|---|---|
| 1 | [RGPD-08](RAPPORT_CONTRE_AUDIT.md#rgpd-08) a | 🔵 | Pages de confidentialité et de mentions légales : données envoyées aux IA, table de django-axes, « interrompre une partie » (retirer la phrase ou demander l'action d'admin à P4), « début » de partie journalisé ; tests | RGPD-01, RGPD-02, SEC-07 | 35 min |
| 2 | [RGPD-09](RAPPORT_CONTRE_AUDIT.md#rgpd-09) | 🔵 | Obtenir les accords de traitement de Groq, OpenRouter et Render, ou reformuler la page | RGPD-03 | 30 min + démarches |
| 3 | [SEC-14](RAPPORT_CONTRE_AUDIT.md#sec-14) | 🔵 | Modération : évaluer un modèle de garde sur les réponses des IA ; normaliser chiffres, séparateurs et caractères invisibles ; compléter la liste | SEC-07 | 1 h 30 |
| 4 | [FON-11](RAPPORT_CONTRE_AUDIT.md#fon-11) | 🟣 | Durée constante des phases de nuit (`engine/`) ; `ai_down` figé la nuit | Constat d'origine (moteur de P3) | 1 h + décision |
| 5 | [FON-15](RAPPORT_CONTRE_AUDIT.md#fon-15) a | ⚪ | Phase de jour à deux joueurs, changement de phase avant les annonces, « Le Village gagnent ! » | FON-10 | 15 min |
| 6 | [FON-12](RAPPORT_CONTRE_AUDIT.md#fon-12) | ⚪ | Personnalités épicènes ; « ton allié loup » conditionnel | QUAL-13 incomplet | 30 min |
| 7 | [QUAL-24](RAPPORT_CONTRE_AUDIT.md#qual-24) | ⚪ | Pages 400 et 403 du jeu ; bandeau IA dans une zone repère | QUAL-17 | 20 min |
| 8 | [QUAL-26](RAPPORT_CONTRE_AUDIT.md#qual-26) | 🔵 | Ajouter seulement les nouveaux messages aux fils `aria-live` ; test au lecteur d'écran | Constat d'origine (`play.js`) | 1 h 30 |
| 9 | [SEC-19](RAPPORT_CONTRE_AUDIT.md#sec-19) | 🔵 | Figer la version de Tailwind, ou versionner le CSS compilé | Constat d'origine (styles de P3) | 15 min |

**Coordination**
- FON-11 touche aussi l'état diffusé (`game/session.py`, P1) pour `ai_down` : modification courte, à signaler à P1.
- `play.js` est touché par P1 (FON-13), P2 (FON-15 b), P3 (QUAL-26, FON-15 a) et P4 (IA-03). Les fonctions sont différentes, mais QUAL-26 réécrit `renderLog` : P3 le fait en premier dans ce fichier.

---

## P4 — Sécurité, configuration, outillage, exploitation (Edilene, 6 h 20)

| Ordre | ID | Niveau | Tâche | Origine | Effort |
|---|---|---|---|---|---|
| 0 | [SEC-17](RAPPORT_CONTRE_AUDIT.md#sec-17) | 🔵 | **Tout de suite** : changer le mot de passe de l'admin de production sur Render, puis le transmettre à l'équipe par un canal sûr (gestionnaire de mots de passe), jamais dans le dépôt ni dans une messagerie | SEC-05 | 5 min |
| 1 | [QUAL-20](RAPPORT_CONTRE_AUDIT.md#qual-20) c | 🟣 | `test_check_deploy_has_no_security_warning` : fixer `FAKE_AI` dans le test | SEC-06 | 10 min |
| 2 | [QUAL-22](RAPPORT_CONTRE_AUDIT.md#qual-22) c | 🔵 | Fusionner dans `dev` les ancres de mutation (`01a09be`, restées sur `feat/p4-securite-outillage`) ; ajouter `qual03_tests_mutation.py` à `run_all.sh` | QUAL-03 | 10 min |
| 3 | [SEC-17](RAPPORT_CONTRE_AUDIT.md#sec-17) | 🔵 | Suite du correctif : `ensure_admin` vérifie aussi un compte existant ; corriger `docs/exploitation.md` | SEC-05 | 20 min |
| 4 | [SEC-18](RAPPORT_CONTRE_AUDIT.md#sec-18) | 🔵 | Erreurs bloquantes pour l'adresse d'admin par défaut et une clé secrète courte ; HSTS à 1 an dans la procédure de mise en ligne | SEC-03, SEC-05, SEC-06 | 30 min |
| 5 | [SEC-16](RAPPORT_CONTRE_AUDIT.md#sec-16) | 🔵 | Identifiant d'admin non trivial ; blocage combiné à l'IP une fois SEC-10 corrigé ; déblocage documenté | SEC-05 | 30 min |
| 6 | [SEC-15](RAPPORT_CONTRE_AUDIT.md#sec-15) | 🔵 | Refuser les pseudos qui contiennent un nom réservé ; marquer l'auteur humain dans le prompt (avec P2) | SEC-04 | 45 min |
| 7 | [FON-18](RAPPORT_CONTRE_AUDIT.md#fon-18) | 🔵 | Normaliser `’` et les tirets ; élargir la liste blanche aux lettres latines étendues | SEC-04 | 20 min |
| 8 | [QUAL-28](RAPPORT_CONTRE_AUDIT.md#qual-28) | 🟣 | Coupe-circuit pilotable sans base (`AI_CALLS_ENABLED`) ; base payante ou recréation planifiée | COUT-04 | 30 min + décision |
| 9 | [IA-03](RAPPORT_CONTRE_AUDIT.md#ia-03) | 🔵 | Coupe-circuit annoncé au joueur, ou partie refusée | COUT-04 | 45 min |
| 10 | [QUAL-25](RAPPORT_CONTRE_AUDIT.md#qual-25) | 🔵 | `/healthz/` en 503 quand la partie ne progresse plus | QUAL-11 | 1 h |
| 11 | [SEC-20](RAPPORT_CONTRE_AUDIT.md#sec-20) | ⚪ | `pip-audit` planifié, outils de développement figés, actions GitHub à jour | SEC-09, QUAL-04 | 40 min |
| 12 | [QUAL-27](RAPPORT_CONTRE_AUDIT.md#qual-27) | ⚪ | `env_int` (et une version décimale) pour les 4 variables de durée | Constat d'origine (`config/`) | 15 min |
| 13 | [QUAL-23](RAPPORT_CONTRE_AUDIT.md#qual-23) c | ⚪ | README (nombre de tests, adresse d'admin, règle de victoire, variables obligatoires) et `docs/exploitation.md` | QUAL-06 | 20 min |

**Coordination**
- SEC-15 (marquage de l'auteur humain) touche `agents/provider.py` : faire la partie prompt avec P2, après FON-14.
- IA-03 ajoute un indicateur à l'état diffusé (`game/session.py`, P1) et un bandeau (`play.html`, `play.js`, P3) : se prévenir.
- SEC-16 dépend de SEC-10 (P1) pour la partie « blocage combiné à l'IP ».
- `config/settings.py` est touché par P4 (SEC-18, QUAL-27), P1 (QUAL-21, réglages de SEC-12) et P2 (commentaire de `FAKE_AI`) : P4 d'abord.

---

## D — Déploiement de la version corrigée (toute l'équipe, en dernier)

À faire une fois les quatre blocs fusionnés dans `dev`, la CI verte et toutes les preuves rejouées.

| Ordre | ID | Action | Effort |
|---|---|---|---|
| 1 | [SEC-13](RAPPORT_CONTRE_AUDIT.md#sec-13) | Renseigner sur Render : `PRIVACY_CONTACT_EMAIL`, `LEGAL_PUBLISHER_ADDRESS`, `LEGAL_PUBLICATION_DIRECTOR`, au moins une clé d'IA, `DJANGO_ADMIN_URL`, et les nouvelles variables des blocs (budget quotidien, coupe-circuit, limite par visiteur) | 10 min |
| 2 | SEC-13 | Fusionner `dev` dans la branche déployée et déployer | 10 min + décision du studio |
| 3 | SEC-13 | Vérifier en ligne : en-têtes CSP et HSTS, cookies `Secure`, `/healthz/` à 200, adresse de l'admin, une partie complète | 10 min |
| 4 | — | Supprimer le service Render de test de SEC-10 | 2 min |

Si le déploiement ne peut pas attendre la fin des corrections, suspendre le service public ou le protéger par mot de passe d'ici là.

---

## Règles communes

- **Un commit par correctif**, au format `fix(<ID>): …` (avec la lettre de la sous-tâche s'il y en a une), avec son test de non-régression, sur la branche du bloc. La fusion dans `dev` passe par une pull request relue par une autre personne, **avec la CI verte**.
- **Vérification** : rejouer la preuve du constat (`audit/preuves/scripts/…` ou `audit/preuves/contre_audit/scripts/…`), qui doit indiquer que le problème n'est plus reproduit, et coller la sortie avant/après dans la pull request.
- **Ordre de fusion** pour les fichiers partagés :
  - `agents/provider.py` : P2, puis P4 (SEC-15), puis P3 (FON-12) ;
  - `config/settings.py` : P4, puis P1, puis P2 ;
  - `game/static/game/play.js` : P3 (QUAL-26), puis les autres ;
  - `agents/client.py` : P2 (PERF-02), puis P1 (FON-19, QUAL-21).
- **Point quotidien** de 10 min à midi et en fin de journée : avancement, blocages, conflits à venir.
- **Si une tâche dérape**, priorité aux constats 🔴, 🟠 et 🟣, puis à la CI. Une tâche non terminée est notée dans le bilan avec sa raison.
