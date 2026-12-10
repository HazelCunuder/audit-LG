# Répartition des corrections — jours 2 et 3

Basée sur le rapport final [`RAPPORT_AUDIT.md`](RAPPORT_AUDIT.md) (commit `94ab311`) : 51 constats, environ 45 h 40 d'effort.

**Mise à jour du 9 décembre 2026** : 3 constats ajoutés au rapport (SEC-10, SEC-11, FON-11 ; 54 constats, ≈ 48 h 10), tous confiés à P1 (+ 2 h 30).

La répartition suit les **zones de code** plutôt que les catégories du rapport : chaque personne travaille surtout dans ses propres fichiers, ce qui limite les conflits de fusion. La charge est équilibrée à environ 11 h 30 par personne.

| | Rôle | Fichiers principaux | Charge |
|---|---|---|---|
| **P1** | Session de jeu et temps réel | `game/session.py`, `game/consumers.py`, `game/views.py` (abandon), `game/providers.py` (HumanProvider) | 14 h (11 h 30 + 2 h 30 ajoutées le 9 déc.) |
| **P2** | Agents IA et coûts | `agents/`, `engine/day.py` | 11 h 30 |
| **P3** | Conformité, interface et règles | `game/templates/`, `game/static/`, `game/styles/`, `engine/engine.py`, `engine/context.py`, `engine/roster.py`, `engine/victory.py`, `agents/prompts.py` | 10 h 55 |
| **P4** | Sécurité, configuration, outillage et exploitation | `config/`, `monitoring/`, `render.yaml`, `requirements*.txt`, `.github/`, README, `game/views.py` (pseudo) | 11 h 45 |

Les noms sont à attribuer en équipe : Alexandre, Edilene, Flora, Hazel.

---

## P1 — Session de jeu et temps réel (14 h)

P1 est sur le **chemin critique** : SEC-01 et SEC-02 sont les deux premières tâches du projet.

| Ordre | ID | Niveau | Tâche | Effort |
|---|---|---|---|---|
| 1 | SEC-01 | 🔴 | Groupe de diffusion propre à chaque partie, vérification du propriétaire à chaque envoi et à chaque action reçue, fermeture des connexions de l'ancienne partie | 2 h |
| 2 | SEC-02 | 🔴 | Minuteur d'abandon armé dès le lancement, limite de parties par IP, durée maximale par partie | 3 h |
| 3 | FON-01 | 🟠 | Gel du compteur d'appels la nuit, en inversant `test_stats_update_live_at_night_too` | 30 min |
| 4 | RGPD-04 | 🟣 | Purge de l'état à l'abandon et après la fin, réinitialisation du propriétaire | 1 h |
| 5 | QUAL-01 | 🟣 | Configuration de `LOGGING`, journalisation des échecs (sans contenu des messages), message « partie interrompue » si le thread de jeu meurt | 2 h |
| 6 | SEC-08 | 🔵 | Vérification des types reçus par le WebSocket, erreur propre au lieu d'un plantage | 30 min |
| 7 | FON-04 | 🔵 | Délai d'un tour humain limité au temps de débat restant | 30 min |
| 8 | QUAL-18 | ⚪ | Diffusion de l'état sur événement plutôt que par sondage toutes les 250 ms | 2 h |
| 9 | SEC-10 | 🔴 | *Ajout du 9 déc.* Limite par IP : identifier le client par la dernière adresse de `X-Forwarded-For` (ajoutée par le proxy de Render), sans `--proxy-headers` ; retirer les « échecs attendus » de `game/tests/test_client_ip.py` | 1 h |
| 10 | SEC-11 | 🟠 | *Ajout du 9 déc.* Remplacement littéral du pseudo dans `agents/provider.py:290` (`lambda m: pseudo`) ; retirer les `xfail` de `tests/agents/test_hostile_pseudos.py` | 30 min |
| 11 | FON-11 | 🟣 | *Ajout du 9 déc.* Durée fixe (ou minimale) des phases de nuit ; retirer l'« échec attendu » de `game/tests/test_hidden_information.py` | 1 h + décision |
| — | QUAL-02 | 🟣 | Passage multi-parties : hors reprise, dépend d'une décision du studio | 1 à 2 j |

**Coordination**
- La limite par IP de SEC-02 suppose que l'application voie la vraie adresse du client, ce qui dépend de la configuration de Daphne derrière le proxy Render (`--proxy-headers`). À régler avec P4 avant de coder la limite. **Non réglé : c'est devenu SEC-10.**
- SEC-10 est **prioritaire** : c'est un constat critique, introduit par la correction de SEC-02. Le traiter avant les tâches 3 à 8 restantes, en vérifiant avec P4 (`render.yaml`) comment le proxy de Render remplit `X-Forwarded-For`.
- SEC-11 touche `agents/provider.py`, la zone de P2 : une ligne, mais prévenir P2. Elle complète SEC-04 (P4), qui reste chargé de la liste blanche de caractères des pseudos.
- FON-11 demande une décision de jeu (les nuits seront plus longues) : la poser au studio avec les autres questions.
- RGPD-04 et QUAL-01 touchent aussi `session.py` : les faire après la fusion de SEC-01 et SEC-02.

---

## P2 — Agents IA et coûts (11 h 30)

| Ordre | ID | Niveau | Tâche | Effort |
|---|---|---|---|---|
| 1 | COUT-01 | 🔴 | Plafond de 2 prises de parole par IA et par jour, budget de jetons par partie | 1 h 30 |
| 2 | COUT-02 | 🟠 | Messages d'IA tronqués à 500 caractères, `max_tokens` ≈ 300, effort de raisonnement minimal | 1 h |
| 3 | PERF-01 | 🟠 | Échéance globale de 20 s par tour d'IA, délai HTTP de 8 s, plus d'attente de 60 s en partie | 1 h 30 |
| 4 | FON-02 | 🟣 | Ne plus envoyer le salon des loups le jour (résumé à la place), filtre de sortie | 2 h |
| 5 | COUT-03 | 🟣 | Fenêtre d'historique et résumé calculé par le moteur, prompt système condensé | 3 h |
| 6 | FON-05 | 🔵 | `response_format` JSON, extraction du premier objet `{…}` | 45 min |
| 7 | FON-03 | 🔵 | Relance du vote aussi quand la cible est invalide | 30 min |
| 8 | FON-09 | 🔵 | Règle de priorité explicite entre rôle et personnalité pour la révélation du rôle | 30 min |
| 9 | COUT-05 | 🔵 | Ne pas construire le client OpenRouter sans clé | 15 min |
| 10 | QUAL-14 | ⚪ | Suppression du code inutilisé (`RoundCostTracker.report()`, `django.contrib.messages`) | 30 min |

**Coordination**
- Mesurer avant et après avec `cout_mesure_partie.py`, `cout01_debat_sans_plafond.py` et `perf01_latence_pire_cas.py`, puis reporter les chiffres dans les objectifs chiffrés du rapport (§ 5).
- FON-09 touche `agents/prompts.py`, comme QUAL-13 et QUAL-19 (P3) : P2 passe en premier, P3 ensuite.
- COUT-03 doit résumer les nuits pour FON-08 (P3) : se mettre d'accord sur le format du résumé.

---

## P3 — Conformité, interface et règles (10 h 55)

| Ordre | ID | Niveau | Tâche | Effort |
|---|---|---|---|---|
| 1 | RGPD-01 | 🟠 | Correction des 4 inexactitudes de la page de confidentialité et de sa date, test qui vérifie la cohérence avec la configuration | 1 h |
| 2 | RGPD-02 | 🟠 | Page `/mentions-legales/`, contact obligatoire en production | 1 h |
| 3 | RGPD-03 | 🟠 | Retrait de `openrouter/free`, `data_collection: deny`, fournisseurs et mécanisme de transfert nommés | 1 h 30 + décision |
| 4 | SEC-07 | 🟣 | Clause d'usage, filtre basique sur le chat | 1 h |
| 5 | IA-01 | 🔵 | Mention « (vote par défaut) » dans l'annonce des votes | 30 min |
| 6 | IA-02 | 🔵 | Badge 🤖 à côté de l'auteur des messages d'IA | 15 min |
| 7 | QUAL-07 | 🔵 | Contraste du bandeau IA porté à au moins 4,5:1 | 15 min |
| 8 | RGPD-05 | 🔵 | Âge minimum affiché (après décision du studio) | 15 min |
| 9 | FON-10 | 🔵 | Règle de victoire validée par le client, affichée et testée | 30 min + décision |
| 10 | FON-06 | 🔵 | Prénoms et personnalités mélangés séparément | 10 min |
| 11 | FON-07 | 🔵 | Rotation du premier orateur | 30 min |
| 12 | FON-08 | 🔵 | Champ privé `my_night_actions` dans le contexte de la sorcière | 1 h 30 |
| 13 | QUAL-08 | 🔵 | Libellés du sélecteur de rôle entre 1024 et 1150 px | 30 min |
| 14 | QUAL-15 | ⚪ | Prénoms des IA et genre grammatical réunis dans une source unique | 15 min |
| 15 | QUAL-12 | ⚪ | Une colonne sur mobile pour la liste des joueurs | 15 min |
| 16 | QUAL-13 | ⚪ | Texte du rôle loup conditionnel, « Actions autorisées » en français | 30 min |
| 17 | QUAL-19 | ⚪ | Consigne contre la « ventriloquie » des IA | 30 min |
| 18 | QUAL-17 | ⚪ | Pages d'erreur 404/500 et favicon aux couleurs du jeu | 30 min |

**Coordination**
- RGPD-01, RGPD-02, RGPD-03 et RGPD-05 attendent des réponses du studio (questions 2, 3 et 5 du rapport, § 6). Les envoyer dès le matin du jour 2 et commencer par les parties qui n'en dépendent pas.
- La page de confidentialité doit refléter les corrections de P1 (RGPD-04 : durée de conservation) et de P2 (fournisseurs) : la relire à la fin du jour 3.
- FON-07 touche `engine/day.py`, la zone de P2 : passer après COUT-01.

---

## P4 — Sécurité, configuration, outillage et exploitation (11 h 45)

P4 commence par l'outillage : tout le monde en profite pour la suite.

| Ordre | ID | Niveau | Tâche | Effort |
|---|---|---|---|---|
| 1 | QUAL-04 | 🔵 | CI GitHub : tests, `ruff`, `pip-audit`, `gitleaks` | 1 h 30 |
| 2 | QUAL-03 | 🔵 | Lanceur de tests unique (`pytest-django`), stabilisation des tests dépendants du temps | 1 h 30 |
| 3 | SEC-03 | 🟣 | Refus de démarrer sans `DJANGO_SECRET_KEY` hors DEBUG | 15 min |
| 4 | SEC-06 | 🟣 | Réglages HTTPS hors DEBUG, `SECURE_PROXY_SSL_HEADER`, CSP | 30 min |
| 5 | SEC-04 | 🟣 | Normalisation des pseudos (NFKC, sans accents), liste blanche de caractères, `ia_N` et `human` interdits | 1 h |
| 6 | SEC-05 | 🟣 | Validateurs de mot de passe, `django-axes`, URL d'admin non triviale | 1 h 30 |
| 7 | SEC-09 | 🔵 | Versions des dépendances figées, Dependabot | 30 min |
| 8 | COUT-04 | 🔵 | Coupe-circuit des appels IA activable sans redéployer | 1 h |
| 9 | QUAL-05 | 🔵 | Clauses `except` et typage corrigés, une seule boucle de partie | 1 h 30 |
| 10 | QUAL-09 | 🔵 | Export de la base de suivi avant son expiration, procédure documentée | 30 min |
| 11 | QUAL-06 | 🔵 | README, `.env.example` et `.gitignore` complétés | 45 min |
| 12 | QUAL-11 | ⚪ | Endpoint `/healthz/` qui vérifie le moteur | 1 h |
| 13 | QUAL-10 | ⚪ | Démarrage à froid documenté | 15 min |
| — | QUAL-16 | ⚪ | Fichier `LICENSE` (décision du studio) | décision |

**Coordination**
- QUAL-05 (boucle de partie unique) touche `game/session.py` et `engine/engine.py` : à faire **après** la fusion de SEC-01 et SEC-02 (P1), en binôme avec P1.
- SEC-04 touche `game/views.py`, comme SEC-02 (P1) : petites fusions, se prévenir.
- SEC-05 et SEC-02 : vérifier avec P1 la configuration proxy et adresse IP (voir P1).

---

## Calendrier

| Moment | P1 | P2 | P3 | P4 |
|---|---|---|---|---|
| **J2 matin** | SEC-01, SEC-02 | COUT-01, COUT-02 | Questions au studio ; RGPD-01, IA-01, IA-02, QUAL-07 | Mise hors ligne ou mot de passe chez l'hébergeur ; QUAL-04, QUAL-03 |
| **J2 après-midi** | FON-01, RGPD-04, SEC-08 ; **SEC-10 dès que possible** | PERF-01, FON-02 | RGPD-02, RGPD-03, SEC-07 | SEC-03, SEC-06, SEC-04, SEC-05 |
| **J3 matin** | QUAL-01, FON-04 | COUT-03, FON-05, FON-03 | FON-10, FON-06, FON-07, FON-08 | SEC-09, COUT-04, QUAL-05 (avec P1) |
| **J3 après-midi** | QUAL-18 ; SEC-11, FON-11 ; relecture croisée | FON-09, COUT-05, QUAL-14 ; mesures après correction | Constats d'interface et pas urgents ; relecture finale de la page de confidentialité | QUAL-09, QUAL-06, QUAL-11, QUAL-10 ; `run_all.sh` complet |
| **Fin J3** | Bilan commun : objectifs chiffrés mis à jour, liste de ce qui n'a pas été fait et pourquoi | | | |

## Règles communes

- **Une correction = un commit** au format `fix(<ID>): …`, avec son test de non-régression, sur une branche `fix/<ID>`, fusionnée par pull request relue par une autre personne.
- **Vérification** : rejouer la preuve du constat (`audit/preuves/scripts/…`), qui doit indiquer que le problème n'est plus reproduit, et coller la sortie avant/après dans la pull request.
- **Ordre de fusion** imposé pour `game/session.py` : SEC-01 → SEC-02 → FON-01 → RGPD-04 → QUAL-01 → QUAL-05 → QUAL-18.
- **Point quotidien** de 10 min à midi et en fin de journée : avancement, blocages, conflits à venir.
- **Si une tâche dérape**, on suit les priorités du rapport : les lots 0 à 2 passent avant tout le reste. Une tâche non terminée est notée dans le bilan avec sa raison.
