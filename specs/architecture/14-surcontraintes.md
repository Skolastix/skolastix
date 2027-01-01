[Architecture technique](../architecture.md) › § 14

## 14. Gestion des Problèmes Surcontraints (Overconstrained Planning)

*Valable pour les deux moteurs (SolverForge reproduit `allows_unassigned` et les mêmes poids). Les
exemples ci-dessous parlent de score `Hard`/`Soft` ; depuis le passage du placement des cours à
trois niveaux (§26.G), les objectifs sont en `Medium` et seule la stabilité reste en `Soft`, mais
le raisonnement sur le niveau `Hard` est inchangé : non-placement à -1, toute autre contrainte dure
à -1000.*

Dans la réalité des établissements scolaires, il arrive fréquemment que les contraintes soient contradictoires (ex: volume d'heures d'un enseignant supérieur à ses disponibilités). Plutôt que de bloquer la résolution en renvoyant un échec ou un emploi du temps rempli de conflits durs physiques, Skolastix implémente le patron d'**Overconstrained Planning** (Planification surcontrainte).

### A. Variables Nullables (`allows_unassigned`)
La variable de planification `timeslot` de la classe `PlanningCourse` est configurée avec `allows_unassigned=True`. Cela autorise le solveur à laisser la variable à `None` (cours non placé), ce qui se traduit dans l'IHM par un cours dans l'état `UNPLACED` sans créneau horaire associé.

### B. Le Piège du Score Trap (Pénalité Soft vs Hard)
Une implémentation classique de l'Overconstrained Planning consiste à pénaliser la non-assignation dans le score `Soft` (ex: `-1 000 000 Soft`) pour donner une priorité absolue à l'assignation par rapport aux vœux. Cependant, en présence de contraintes `Hard` strictes, cette configuration crée un **piège de score (score trap)** :
* Un cours non placé a un score de `0 Hard / -1 000 000 Soft`.
* Le placer sur un créneau occupé (conflit de professeur) dégrade le score à `-1 Hard / 0 Soft`.
* Les scores `Hard` étant strictement prioritaires sur les `Soft` dans Timefold, le solveur considère `-1 Hard` comme infiniment pire que `0 Hard`. Il refuse donc de faire passer temporairement un cours à l'état conflictuel pour réorganiser l'emploi du temps, ce qui bloque la recherche locale dans un minimum local.

### C. Alignement des Pénalités sur le Score Hard (`ONE_HARD` pour la non-assignation, `of_hard(1000)` pour tout le reste)
Pour surmonter cette impasse, Skolastix applique une pénalité de non-assignation directement dans le score **`Hard`** via la contrainte `penalize_unassigned_course` (`COURSE_PLACEMENT`) / `unassigned_room_assignment_penalty` (`CLASSROOM_ASSIGNMENT`), avec un poids de `1` (`HardSoftScore.ONE_HARD`) — ce sont les DEUX SEULES contraintes dures de tout le solveur à rester à ce poids, délibérément : ce sont les valves d'échappement de l'Overconstrained Planning, la référence par rapport à laquelle tout le reste doit être strictement plus cher.

```mermaid
graph TD
    classDef state fill:#f9f,stroke:#333,stroke-width:2px;
    classDef good fill:#bbf,stroke:#333,stroke-width:2px;
    classDef bad fill:#fbb,stroke:#333,stroke-width:2px;

    A["Non assigné (-1 Hard)"] -->|Coûte 1000x moins cher qu'une violation| C("Placé sans Conflit (0 Hard)")
    A -.->|Mouvement rejeté : -1000 Hard, bien pire que rester non assigné| B("Placé avec Conflit (-1000 Hard)")

    class C good;
    class B bad;
```

* **Historique (première version, révisée après audit)** : la version initiale de ce patron laissait *toutes* les contraintes dures à `ONE_HARD`, y compris les conflits génériques (professeur/salle/division déjà occupés) — non-assignation et conflit coûtaient alors tous deux `-1 Hard`, permettant au hill-climbing de transiter temporairement par un état en conflit (« plateau », mouvement à coût nul) avant de le résoudre en décalant le cours gênant. Un audit complet du fichier de contraintes (suite à l'introduction de l'option `Course.forbid_break_overlap`, voir `spec.md` BR-004) a montré que ce plateau était en réalité un piège : à égalité stricte de score, rien ne garantit qu'un hill-climbing sans mouvement latéral choisisse de résoudre le conflit plutôt que de s'y arrêter durablement — constaté empiriquement sur plusieurs contraintes (`leaf_classroom_unsuited`, `resource_preference_hard`, `room_preference_hard`, puis généralisé) et confirmé par deux régressions découvertes dans `test_solver.py` (`test_solver_subject_constraint_optionality`/`_division_scope` validaient sans le vouloir un débordement de journée silencieusement toléré, exactement à cause de cette égalité).
* **Politique actuelle** : toutes les contraintes dures, dans les deux domaines (`COURSE_PLACEMENT` et `CLASSROOM_ASSIGNMENT`), sont à `HardSoftScore.of_hard(1000)`, à l'exception des deux valves d'échappement ci-dessus. Un cours/une affectation non assigné(e) est donc **toujours** strictement moins coûteux que n'importe quelle violation de contrainte dure — le hill-climbing dispose d'un gradient net vers « laisser non placé » chaque fois qu'aucun créneau valide n'existe, sans jamais de mouvement latéral ambigu. Pour les contraintes à poids variable (ex: `teacher_max_hours_per_day`, pondérée par l'ampleur du dépassement × 10), seul le poids de base passe à `of_hard(1000)` — le multiplicateur par match (2ᵉ argument de `.penalize`) reste inchangé, donc les proportions internes à chaque contrainte (1h de dépassement vs 3h) sont préservées, seulement mises à l'échelle globalement.
* **Résilience** : si le problème est réellement insoluble, le solveur choisit systématiquement de laisser le cours non placé (`-1 Hard`) plutôt que de forcer son affectation sur un créneau qui générerait une violation (`-1000 Hard` ou pire en cas de cumul).
