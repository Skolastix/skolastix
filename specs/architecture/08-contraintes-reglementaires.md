[Architecture technique](../architecture.md) › § 8

## 8. Intégration des Contraintes Réglementaires (Enseignants & Divisions) dans les Moteurs

Nous avons modélisé et intégré l'ensemble des contraintes administratives et réglementaires des enseignants et des divisions (classes) dans les moteurs de résolution. Écrites d'abord pour **Timefold**, elles sont portées à l'identique, sous les mêmes noms, dans **SolverForge** (`klepsydrix_solver_core/src/course_placement/constraints.rs`) : voir §26.

### A. Aperçu de l'Architecture

Pour maintenir la compatibilité générique et maximiser les performances de calcul, ces règles sont modélisées comme des **Faits de Problème** (Problem Facts) statiques au sein du solveur, chargés dynamiquement à partir de la base de données.

```mermaid
graph TD
    DB[(Base de données : ResourceConstraint)] -->|gather_course_placement_data| DTO[DTOs neutres]
    DTO -->|Adaptateur SolverForge| SF[constraints.rs]
    DTO -->|Adaptateur Timefold| TF[constraints.py]
    SF -->|Pénalités de score| HS[HardMediumSoftScore]
    TF -->|Pénalités de score| HS
```

### B. Contraintes Intégrées

Chaque contrainte est analysée de manière dynamique et évaluée à l'aide d'opérations d'ensembles Python hautement optimisées (via `to_set()`) pour rester 100% conforme aux types Python natifs et contourner toutes les limitations de conversion de types JVM lors de l'exécution.

#### 1. Réglementations des Enseignants
* **Limites d'Heures Journalières (`max_hours_per_day`)** : Le nombre total de sessions planifiées par jour ne doit pas dépasser la limite personnalisée de l'enseignant.
* **Limites d'Heures Matin / Après-midi (`max_hours_per_am` / `max_hours_per_pm`)** : Restreindre le volume horaire du matin (heure < 12) ou de l'après-midi (heure >= 12) sur chaque journée.
* **Limitation à une Demi-Journée (`only_one_half_day_per_day`)** : Interdiction stricte de travailler à la fois le matin et l'après-midi le même jour.
* **Heures de Début Tardif / Fin Anticipée (`late_start_limit` / `early_end_limit`)** : Imposer des restrictions d'heures limites de début ou de fin de journée sur la semaine.
* **Jours de Présence & Libérés (`max_presence_days` / `min_free_days`)** : Garantir le respect des quotas contractuels de jours travaillés et de jours libres.
* **Amplitude quotidienne (`Teacher max presence hours per day`)** : `max_presence_hours_per_day`, indépendant de `max_presence_days_per_week` ; chaque minute au-delà de l'amplitude permise (fin du dernier cours − début du premier), cumulée sur les jours, coûte 1000 en hard.
* **Demi-journées libres (`Teacher min free half days per week`)** : `min_free_half_days_per_week`, comptées sur `2 × grid_day_count` demi-journées ; `grid_day_count` (jours distincts des créneaux actifs) est recopié sur chaque contrainte à la collecte (`course_placement_common.py`), au lieu des 5 jours supposés par `min_free_days`. Chaque demi-journée manquante coûte 10 × 1000 en hard.

Ces deux règles, et les trois règles « matières » du 2 ter, sont restées saisissables dans l'IHM
sans être lues par aucun moteur jusqu'en décembre 2026 ; `backend/app/modules/timetable_solver/tests/test_rules_enforced_by_both_engines.py`
le démontrait, puis vérifie depuis que les deux moteurs les appliquent avec des scores identiques.
Les règles en heures évaluent séparément la semaine A et la semaine B et retiennent la pire.
* **Demi-Journées Travaillées (`max_worked_am` / `max_worked_pm`)** : Limiter le nombre total de matinées ou d'après-midi travaillés par semaine.

#### 2. Réglementations des Divisions
* **Limites d'Heures Journalières (`max_hours_per_day`)** : Encadrement de la charge de cours quotidienne totale subie par une classe.
* **Volume Horaire Matin / Après-midi (`max_hours_per_am` / `max_hours_per_pm`)** : Équilibrage standardisé des heures sur les demi-journées.

#### 2 bis. Trous hebdomadaires (`max_gap_hours_per_week`, enseignants et divisions)

Champ de `ResourceConstraint`, longtemps présent en base sans être lu par aucun moteur ; pris en
compte depuis décembre 2026 (plan de migration, point 38). Un « trou » est le temps non couvert,
dans une journée, entre le premier et le dernier cours de la ressource (jamais les bords de
journée), sommé sur la semaine. Calculé séparément pour la semaine A et la semaine B, en retenant
la pire des deux, pour ne pas inventer un trou entre deux cours qui n'ont jamais lieu la même
semaine. Deux contraintes par ressource, toutes deux de niveau **medium** (objectif, pas règle
dure) :
* **Minimisation** (`Teacher/Division gap minimization`) : chaque minute de trou coûte 1 point,
  même sous le seuil toléré ;
* **Tolérance** (`Teacher/Division gap tolerance`) : la part qui dépasse `max_gap_hours_per_week`
  coûte 10 points par minute.

#### 2 ter. Règles entre matières à seuil (`SubjectToSubjectConstraint`)

Comme les autres règles « matières », chacune existe en paire **Mandatory** (hard, 1000) /
**Optional** (medium, 1), selon `is_optional` :
* **`Subject Min Free Half Days Between`** (`min_free_half_days_between`) : une paire de cours de
  A et B d'une même classe dont l'écart d'index de demi-journée (`_half_day_index`) est inférieur
  ou égal au minimum est pénalisée une fois ;
* **`Subject Max Hours Per Day`** / **`Subject Max Hours Per Half Day`** (`max_hours_per_day`,
  `max_hours_per_half_day` de la contrainte de matière) : par classe, les minutes des cours de A
  et B sont cumulées par jour ou demi-journée ; chaque minute au-delà du seuil est pénalisée. À la
  différence de `max_hours_per_day` des enseignants et des classes, qui compte des cours, ces
  règles comptent de vraies durées (côté Rust, champs `max_minutes_per_day/half_day`).

#### 3. Objectifs de confort hérités de la V1

Quatre objectifs posés dès la V1 (mai 2026), toujours actifs. Leurs noms sont identiques dans les
deux moteurs (`constraints.rs` de SolverForge, `constraints.py` de Timefold). « Consécutifs »
signifie : le même jour, le second commence exactement à la fin du premier. Le test est commun aux trois
règles (`back_to_back` / `_back_to_back`) et vaut pour deux cours de durées différentes, dans
n'importe quel ordre. Jusqu'au 2026-12-27, il comparait l'écart des débuts à la durée du premier
cours *de la paire* (ordre des identifiants), pas du premier de la journée : un cours de 1 h 30 suivi
d'un cours de 1 h n'était pas vu comme consécutif (fausse alerte « trou » sur la grille), et deux
cours séparés d'une demi-heure pouvaient l'être.

| Contrainte | Score | Intention |
|---|---|---|
| `Teacher time efficiency` | récompense, 1 medium par paire | regrouper sans pause les cours d'un même enseignant dans la journée, plutôt que de les éparpiller |
| `Division time efficiency` | récompense, 1 medium par paire | même chose pour une classe |
| `Student group subject variety` | pénalité, 1 medium par paire | éviter qu'une classe enchaîne deux cours consécutifs de la même matière |
| `Teacher room continuity` (+ variante `with fixed booking`) | pénalité, 1 soft par changement de salle, ×10 si l'assistant optimise pour les enseignants | limiter les changements de salle d'un enseignant entre deux cours qui se suivent |

La dernière appartient à l'**attribution des salles** (CLASSROOM_ASSIGNMENT), pas au placement des
cours : elle a remplacé `Teacher room stability` quand les salles ont été sorties du placement
(août 2026). L'ancienne version pénalisait toute paire de cours d'un enseignant en salles
différentes, même éloignées dans la semaine ; la nouvelle ne compte que les changements entre voisins
consécutifs. `Division room continuity` en est l'équivalent pour les classes. Comme ces contraintes
ne font pas partie du score du placement, elles n'apparaissent jamais dans les alertes de la grille
après un déplacement manuel.

---

### C. Modèle d'Implémentation Technique

*Implémentation Timefold, décrite telle qu'écrite à l'origine (`timefold_engine/constraints.py`).
Côté SolverForge, le même fait existe en Rust (`ResourceConstraintInput` traduit en
`ResourceConstraint`, `klepsydrix_solver_core/src/course_placement/domain.rs`) avec la même
logique d'évaluation.*

#### 1. Fait de Planification `PlanningResourceConstraint`
Nous avons introduit un fait de planification générique mappé directement sur le modèle ORM `ResourceConstraint`, évitant ainsi toute duplication de code :

```python
@dataclass
class PlanningResourceConstraint:
    id: int
    resource_type: str
    resource_id: typing.Optional[int]
    # Attributs réglementaires...
```

#### 2. Exposition des Faits via `PlanningTimetable`
La classe `@planning_solution` porte désormais la collection complète :
```python
resource_constraints: Annotated[List[PlanningResourceConstraint], ProblemFactCollectionProperty] = field(default_factory=list)
```

#### 3. Formulation de Contraintes Python Ultra-Optimisées
En utilisant `to_set()` sur le flux `UniConstraintStream` (avant de joindre les contraintes), nous obtenons des évaluations élégantes, extrêmement rapides et totalement sécurisées contre les conflits de types JPype :

```python
def teacher_late_start_limit(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None and course.teacher is not None)
        .group_by(
            lambda course: course.teacher,
            ConstraintCollectors.to_set(lambda course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher, timeslots_set: teacher.id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher, timeslots_set, rc: rc.late_start_time is not None and rc.late_start_days_per_week is not None)
        .filter(lambda teacher, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.hour < int(rc.late_start_time.split(':')[0])}) > (5 - rc.late_start_days_per_week))
        .penalize(
            HardSoftScore.of_hard(1000),
            lambda teacher, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.hour < int(rc.late_start_time.split(':')[0])}) - (5 - rc.late_start_days_per_week)) * 10
        )
        .as_constraint("Teacher late start limit")
    )
```
