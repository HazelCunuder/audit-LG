# À revérifier après la fusion du travail de tout le monde

Note de travail du 9 décembre 2026 (branche `feat/correction-alex`, P1). Ce n'est pas un livrable : à reprendre une fois toutes les branches fusionnées, avant de corriger SEC-10, SEC-11 et FON-11.

## 1. Après la fusion, avant toute correction

- [ ] Les deux suites passent : `pytest` et `python manage.py test game monitoring`. Au 9 décembre, sur cette branche : 306 réussis + 11 échecs attendus, et 145 tests OK dont 3 échecs attendus.
- [ ] Les nouveaux tests s'appuient sur des fonctions internes que les autres ont pu modifier. S'ils cassent, adapter le test sans changer ce qu'il vérifie :
  - `game/tests/test_hidden_information.py` : `session._record_ai_call`, `_set_thinking`, `_notify`, `snapshot()`, `RouterProvider` ;
  - `tests/agents/test_hostile_pseudos.py` : `AIActionProvider._build_user_content`, `get_action` ;
  - `game/tests/test_client_ip.py` : `game/views.py::_client_ip`, la ligne `startCommand` de `render.yaml` ;
  - `game/tests/test_concurrency.py` : `session.start`, `session.abandon` ;
  - `tests/engine/test_invariants_many_games.py` : `run_night_cycle`, `run_day_cycle`, `state.night_actions`.
- [ ] Relancer `bash audit/preuves/scripts/run_all.sh`, puis les trois nouvelles preuves, qui ne sont **pas** dans `run_all.sh` : `sec10_limite_ip_proxy.py`, `sec11_pseudo_antislash.py`, `fon11_duree_phase_sorciere.py`.
- [ ] Si quelqu'un a ajouté des constats au rapport, recompter les chiffres clés : au 9 décembre, 54 constats et ≈ 48 h 10.

## 2. Preuves dont le résultat est trompeur

- [ ] **`fon01_compteur_nuit.py` affiche « FAILLE CONFIRMÉE » même une fois FON-01 corrigé.** Il compte les appels faits pendant la phase de la sorcière, pas la valeur affichée au joueur, et son `verdict(True, …)` se déclenche toujours. Vérifier FON-01 avec `game/tests/test_hidden_information.py`, pas avec ce script.
- [ ] **`qual03_tests_mutation.py` : « M13 TUÉ » a changé de sens.** Avant, cela voulait dire qu'un test protégeait la faille. Maintenant, `test_stats_frozen_at_night` refuse un compteur remis à zéro : ce sont les tests qui protègent la correction.
- [ ] Le dire dans le bilan, pour qu'un lecteur du rapport ne croie pas FON-01 toujours ouvert.

## 3. Pendant et après les corrections de SEC-10, SEC-11 et FON-11

- [ ] **SEC-10 : confirmer dans la documentation de Render** que son proxy ajoute l'adresse réelle du client **à la fin** de `X-Forwarded-For`. `test_client_ip.py` repose sur cette hypothèse.
- [ ] Après chaque correction :
  - retirer les marques « échec attendu » (`expectedFailure`, `xfail(strict=True)`). Elles signalent un « succès inattendu » dès que la faille est corrigée ;
  - relancer la preuve correspondante, qui doit afficher `[non reproduit]`.
- [ ] **SEC-11 et SEC-04 (P4) :** vérifier que la liste blanche de caractères et le remplacement littéral vont ensemble. Les pseudos de `test_hostile_pseudos.py` refusés à l'accueil doivent être retirés du test, ou testés au niveau de la vue.
- [ ] **FON-11 allonge les nuits.** Rejouer la simulation de durée de partie et vérifier qu'une partie lente reste sous la durée maximale de 45 min. Au 9 décembre, le maximum observé était de 25 min.
- [ ] Rejouer cette même simulation après COUT-01 et PERF-01 (P2) : la durée des débats et des tours d'IA aura changé.

## 4. Relire en entier la correction de SEC-02

Elle est la cause de SEC-10 et de trois des nouveaux points ci-dessous. Relire `e5de4af` en entier : limite par IP, abandon automatique, durée maximale.

## 5. Problèmes confirmés le 9 décembre, pas encore dans le rapport

À décider en équipe : les ajouter au rapport (fiche + script de preuve) et les attribuer.

| Problème | Niveau proposé | Preuve (à refaire en script) | Pour qui |
|---|---|---|---|
| La page de confidentialité dit que l'application n'enregistre pas l'IP, alors que `start_limiter` la garde 1 h, même après « Abandonner » | 🟣 | Partie lancée puis abandonnée : `start_limiter._starts` contient encore l'IP | P3 (page) + P1 |
| 3 parties par heure, c'est moins que le rythme d'un joueur normal (partie médiane de 5 à 14 min) ; une famille ou une classe derrière la même box partage le quota | 🔵 + décision du studio | Simulation de 3 600 parties, horloge simulée | P1 |
| Un joueur coupé automatiquement (inactivité, durée maximale, effacement) est renvoyé à l'accueil sans explication (`play.js:30`) ; le minuteur annonce seulement « une action par défaut sera choisie » | 🔵 | Lecture du code | P1 + P3 (interface) |
| `agents/provider.py:304` (`except Exception: return None`) n'écrit rien dans le journal : SEC-11 était invisible en production | 🔵 (complément de QUAL-01) | Preuve SEC-11 : 13 réponses jetées, 0 ligne de journal | P2 |

Les scripts de ces vérifications sont **temporaires** et seront effacés au prochain nettoyage : `/tmp/claude-1000/s/011467302010/scratchpad/` (`ip_conservee.py`, `duree_partie.py`, `diff_prompt.py`, `db_conn.py`). Les réécrire dans `audit/preuves/scripts/` si on garde ces constats.

## 6. Hypothèses réfutées, à ne pas rechercher une seconde fois

- Une partie lente dépasse 45 min : non, 25 min au plus (à revérifier après FON-11, voir § 3).
- Un joueur silencieux est abandonné pour inactivité : non, les boutons « Passer », « Ne rien faire » et « Laisser faire » existent.
- Le prompt d'une IA dépend des rôles secrets des autres : non, 0 différence.
- Le suivi des coûts laisse des connexions à la base ouvertes : non, 0 après 30 parties.
- Le moteur plante sur `{"action": "x"}` : c'est vrai, mais `agents/schema.py` bloque ces réponses en amont. Ce n'est pas exploitable.
