import typing
from dataclasses import dataclass, field
from typing import Annotated, List

# La JVM démarre ICI (premier `ensure_init()` réellement atteint dans tout le code — vérifié
# empiriquement : `import timefold.solver`/`timefold.solver.config` seuls ne la démarrent PAS,
# JPype le fait uniquement au premier `ensure_init()` explicite). Par défaut, Timefold la démarre
# sans arguments particuliers — un crash JVM (ex: bug natif de la JVM elle-même, jamais vu en
# pratique mais possible) écrirait alors un `hs_err_pid<N>.log` dans le répertoire COURANT du
# process (la racine du dépôt, voir start_services.sh — uvicorn y est lancé sans `cd` préalable),
# jamais nettoyé ; et sans `-Xmx` explicite, la JVM (partagée par TOUTES les résolutions du
# process, voir solver_orchestration.py) se laisse par défaut jusqu'à 1/4 de la RAM de la machine —
# un risque de swap si plusieurs résolutions volumineuses tournent en même temps (voir
# architecture.md, "Concurrence des résolutions"). `timefold.solver.init(...)`, appelé explicitement AVANT ce
# `ensure_init()` (qui lève `RuntimeError` si appelé après que la JVM a démarré), permet de fixer
# les deux (`-XX:ErrorFile=...`, `-Xmx...`).
import jpype
from timefold.solver.domain import (
    PlanningEntityCollectionProperty,
    PlanningId,
    PlanningPin,
    PlanningScore,
    PlanningVariable,
    ProblemFactCollectionProperty,
    ValueRangeProvider,
    planning_entity,
    planning_solution,
)

# Patch PlanningScore to enforce HardSoftLongScore type in Java layer
# to avoid translation type issues in JPype/Timefold
from timefold.solver.domain._annotations import ensure_init
from timefold.solver.score import Constraint, ConstraintFactory, HardMediumSoftScore, Joiners, constraint_provider

from backend.app.modules.timetable_solver.models.course_placement_common import (
    SOFT_FREEZE_MOVE_PENALTY,
    SOFT_FREEZE_UNPLACED_PENALTY,
)

if not jpype.isJVMStarted():
    from pathlib import Path

    import timefold.solver
    from _jpyinterpreter import get_default_jvm_path

    from backend.app.modules.timetable_solver.models.config import solver_config

    # parents[6] : racine du dépôt, depuis
    # backend/app/modules/timetable_solver/models/timefold_engine/ (module timetable_solver, plan de
    # modularité lot 7). Rangé sous logs/, avec les autres journaux du développement
    # (start_services.sh).
    _jvm_log_dir = Path(__file__).resolve().parents[6] / "logs" / "log_jvm"
    _jvm_log_dir.mkdir(parents=True, exist_ok=True)
    timefold.solver.init(
        get_default_jvm_path(),
        f"-XX:ErrorFile={_jvm_log_dir}/hs_err_pid%p.log",
        f"-Xmx{solver_config.jvm_max_heap_mb}m",
    )

ensure_init()
from timefold.solver._timefold_java_interop import register_python_java_type_mappings

register_python_java_type_mappings()

from ai.timefold.solver.core.api.score.buildin.hardsoftlong import HardSoftLongScore as JavaHardSoftLongScore

original_planning_score_init = PlanningScore.__init__
def patched_planning_score_init(self, *args, **kwargs):
    original_planning_score_init(self, *args, **kwargs)
    self.field_type_override = JavaHardSoftLongScore
PlanningScore.__init__ = patched_planning_score_init  # type: ignore[method-assign]  # correctif posé à l'import, voulu

# COURSE_PLACEMENT est passé à `HardMediumSoftScore` (3 niveaux — plan_migration_multi_solver.md,
# annexe "stabilité comme pur départage") ; CLASSROOM_ASSIGNMENT (`room_constraints.py`) reste à 2
# niveaux et continue d'utiliser `Annotated[HardSoftScore, PlanningScore]` TEL QUEL, via le
# monkeypatch ci-dessus — jamais touché. Le patch ci-dessus est GLOBAL à la classe `PlanningScore`
# (toute instanciation, quel que soit le champ/la classe annotée, reçoit le MÊME override — vérifié
# empiriquement : `PlanningScore()` n'est matérialisée que tard, par `_jpyinterpreter/annotations.
# py::get_java_annotations`, sans jamais recevoir le type Python voisin dans `Annotated[...]`), donc
# une SOUS-CLASSE dédiée ici plutôt qu'un second monkeypatch global qui devrait deviner quel champ
# il traite — même motif que `PlanningPin`/`PlanningPinToIndex` (`timefold/solver/domain/_
# annotations.py`), qui utilisent déjà `field_type_override` comme paramètre normal de
# `JavaAnnotation.__init__` pour la même raison (éviter qu'une taille Python générique se traduise
# vers un type Java trop étroit). Vérifié par un repro standalone (score Python résultant bien une
# vraie instance `HardMediumSoftScore`, `hard_score`/`medium_score`/`soft_score` corrects) avant
# d'appliquer ici.
from ai.timefold.solver.core.api.score.buildin.hardmediumsoftlong import (
    HardMediumSoftLongScore as JavaHardMediumSoftLongScore,
)


class PlanningScoreMediumLong(PlanningScore):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.field_type_override = JavaHardMediumSoftLongScore

from timefold.solver.score import ConstraintCollectors

# --- ENTITÉS DE PLANIFICATION TIMEFOLD ---

@dataclass
class PlanningTeacher:
    id: int
    name: str
    # Demi-pension (spec.md BR-006) : fenêtres des services qui accueillent les enseignants, à plat
    # [début, fin, masque des jours, début, fin, masque, ...] (masque : 1 << jour) — vide si aucun
    # service ou enseignant dispensé. Miroir de `Teacher::half_board_windows` (domain.rs).
    half_board_windows: List[int] = field(default_factory=list)
    half_board_step: int = 30

@dataclass
class PlanningNonTeachingStaff:
    id: int
    first_name: str
    last_name: str

@dataclass
class PlanningDetachedStudent:
    """
    Élève détaché dans un cours, avec la période de sa ligne en jours ordinaux (voir
    course_placement_common.DetachedStudentData) — miroir de `DetachedStudent` (domain.rs).
    """
    student_id: int
    begin_day: int
    end_day: int


@dataclass
class PlanningClassroom:
    id: int
    name: str
    # Optional : NULL = capacité illimitée (voir plan salles §1.1) — un simple `int` ici casse la
    # traduction bytecode Python->Java de Timefold (AttributeError côté Java) dès qu'une instance
    # porte capacity=None, vérifié empiriquement.
    capacity: typing.Optional[int] = None


@dataclass
class PlanningDivision:
    id: int
    name: str
    max_pedagogic_weight_per_day: typing.Optional[float] = None
    max_pedagogic_weight_per_morning: typing.Optional[float] = None
    max_pedagogic_weight_per_afternoon: typing.Optional[float] = None
    # Demi-pension : fenêtres des services qui accueillent les classes (à plat, voir
    # PlanningTeacher), pour déduire le repas du trou (BR-003) — vide si dispensée ou sans service.
    half_board_windows: List[int] = field(default_factory=list)


@dataclass
class PlanningHalfBoardDay:
    """Demi-pension, règle 2 (capacité) et équilibrage : un jour, ses services pour les classes à plat
    [début, fin, capacité (-1 = illimitée), ...] et les places des profils ce jour-là à plat [profil,
    places, ...] ; `balance` = paramètre « équilibrer automatiquement ». Miroir de `HalfBoardDay`
    (domain.rs)."""
    id: int
    day: int
    windows: List[int] = field(default_factory=list)
    seats: List[int] = field(default_factory=list)
    balance: bool = False


@dataclass
class PlanningHalfBoardProfile:
    """Demi-pension (spec.md BR-006) : un profil d'élèves d'une classe et ses fenêtres de services
    (à plat). Les cours qui le concernent portent son id (`PlanningCourse.half_board_profile_ids`).
    Miroir de `HalfBoardProfile` (domain.rs)."""
    id: int
    division_id: int
    half_board_windows: List[int] = field(default_factory=list)
    half_board_step: int = 30


@dataclass
class PlanningSiteResource:
    """Sites distants (spec.md BR-007) : une ressource évaluée (enseignant, personnel ou unité de
    classe), avec les trajets vus par son public à plat [site a, site b, durée, aux pauses (0/1),
    ...], les instants de pause, le pas horaire et ses maximums de changements. Les cours portent
    ses segments (`PlanningCourse.site_segments`). Miroir de `SiteResource` (domain.rs)."""
    id: int
    travels: List[int] = field(default_factory=list)
    pauses: List[int] = field(default_factory=list)
    step: int = 30
    max_changes_per_day: typing.Optional[int] = None
    max_changes_per_week: typing.Optional[int] = None


@dataclass(frozen=True)
class PlanningTimeslot:
    """frozen=True (et non le simple @dataclass des autres faits de ce fichier) : nécessaire pour
    que cette classe reste hachable en Python pur. Par défaut, un dataclass avec eq=True (implicite)
    et frozen=False met __hash__ à None — sans incidence sur l'évaluation normale du score (tout
    reste traduit en bytecode JVM par JPype, qui utilise hashCode/equals Java), mais
    SolutionManager.explain() a besoin de manipuler ces objets comme des set/dict Python natifs pour
    les 7 contraintes qui groupent via ConstraintCollectors.to_set(lambda teacher, course:
    course.timeslot) (teacher_max_hours_per_pm, teacher_only_one_half_day_per_day,
    teacher_late_start_limit, teacher_early_end_limit, teacher_max_presence_days,
    teacher_min_free_days, teacher_max_worked_am) — sans frozen=True, explain_timetable_score
    plantait (TypeError: unhashable type: 'PlanningTimeslot') dès que l'une de ces contraintes
    était active. Jamais muté après construction (vérifié), donc sans risque."""
    id: int
    day_of_week: int
    minutes_from_midnight: int
    absolute_end_of_day: int
    noon_boundary_minutes: int
    morning_break_minutes: typing.Optional[int] = None
    afternoon_break_minutes: typing.Optional[int] = None


# Fonctions nommées à arg scalaire/objet plutôt que propriétés sur PlanningTimeslot — même
# précaution déjà en place dans room_constraints.py (_rooms_overlap, _pair_bounds...). Une
# @property a d'abord été essayée ici : mesurablement plus lente à l'évaluation (franchissement
# JPype d'un appel de méthode plutôt qu'un accès de champ), au point de faire échouer un test
# solveur borné en temps (CH terminée prématurément, cours non placé).
#
# PIÈGE JPype confirmé en écrivant ce fichier (RuntimeError Java "X does not exist in global
# scope") : ces fonctions sont sûres à appeler depuis un lambda SIMPLE passé à Timefold (voir
# _share_reference_period plus bas, qui les appelle en cascade), y compris depuis une lambda de
# 2 niveaux — mais PAS depuis l'intérieur d'une generator/set-comprehension elle-même passée à
# Timefold (`any(_is_morning(ts) for ts in ...)`, `{... for ts in ... if _is_morning(ts)}`) :
# jpyinterpreter échoue alors à résoudre le nom de la fonction à l'exécution. Dans ce cas précis,
# revenir à la comparaison inline (`ts.minutes_from_midnight < ts.noon_boundary_minutes`) au lieu
# d'appeler la fonction — voir teacher_max_worked_am/pm plus bas pour l'exemple.
def _is_morning(ts: PlanningTimeslot) -> bool:
    return ts.minutes_from_midnight < ts.noon_boundary_minutes


def _half_day_index(ts: PlanningTimeslot) -> int:
    """Index de demi-journée sur la semaine (0 = lundi matin, 1 = lundi après-midi, 2 = mardi
    matin, ...) — utilisé par les contraintes CUSTOM_HALF_DAYS."""
    return (ts.day_of_week - 1) * 2 + (0 if _is_morning(ts) else 1)


@dataclass
class PlanningClassPartLink:
    class_part_a_id: int
    class_part_b_id: int


@dataclass
class PlanningPreference:
    id: int
    resource_type: str
    resource_id: int
    timeslot_id: int
    preference_level: str
    week_type: str = "W"
    period_ids: List[int] = field(default_factory=list)
    period_mask: int = 0


@dataclass
class PlanningCourseToCourseConstraint:
    id: int
    type: str  # 'FORCE_SAME_SCOPE', 'FORBID_SAME_SCOPE', 'ORDER', 'FORBID_CONSECUTIVE'
    scope: str = "SLOT"  # 'SLOT', 'DAY', 'HALF_DAY', 'QUINZAINE', 'CUSTOM_HALF_DAYS'
    custom_half_days: typing.Optional[int] = None
    course_ids: List[int] = field(default_factory=list)
    is_optional: bool = True
    label: typing.Optional[str] = None


@dataclass
class PlanningResourceConstraint:
    id: int
    resource_type: str
    resource_id: typing.Optional[int]
    is_optional: bool = True
    target_subject_a_id: typing.Optional[int] = None
    
    # Subject constraints
    target_subject_b_id: typing.Optional[int] = None
    incompatible_same_half_day: bool = False
    incompatible_same_day: bool = False
    incompatible_two_consecutive_days: bool = False
    min_free_half_days_between: typing.Optional[int] = None
    prevent_consecutive_a_then_b: bool = False
    prevent_consecutive_b_then_a: bool = False
    max_hours_per_day: typing.Optional[float] = None
    max_hours_per_half_day: typing.Optional[float] = None
    weekly_order: str = "NONE"
    group_course_order: str = "NONE"
    max_separation: str = "NONE"
    division_ids: typing.List[int] = field(default_factory=list)  # Périmètre de classes (vide = toutes)

    # Teacher / Division constraints
    max_hours_per_am: typing.Optional[float] = None
    max_hours_per_pm: typing.Optional[float] = None
    max_presence_days_per_week: typing.Optional[int] = None
    max_presence_hours_per_day: typing.Optional[float] = None
    late_start_days_per_week: typing.Optional[int] = None
    late_start_time: typing.Optional[str] = None
    early_end_days_per_week: typing.Optional[int] = None
    early_end_time: typing.Optional[str] = None
    min_free_days_per_week: typing.Optional[int] = None
    min_free_half_days_per_week: typing.Optional[int] = None
    max_worked_am_per_week: typing.Optional[int] = None
    max_worked_pm_per_week: typing.Optional[int] = None
    only_one_half_day_per_day: bool = False
    max_gap_hours_per_week: int = 2
    grid_day_count: int = 5  # jours de la grille, voir course_placement_common.ResourceConstraintData


def hierarchy_overlap(c1: 'PlanningCourse', c2: 'PlanningCourse') -> bool:
    if c1.parent_id is not None and c1.parent_id == c2.id:
        return False
    if c2.parent_id is not None and c2.parent_id == c1.id:
        return False
    if c1.parent_id is not None and c2.parent_id is not None and c1.parent_id == c2.parent_id:
        return False
    return True

@dataclass
class PlanningGroupDemand:
    """
    Fait (pas une entité) : le besoin d'un cours PARENT en salles d'un groupe donné — voir plan
    salles §2.1. `needed_count` = quantity de la ligne CourseClassroomRequirement du parent
    pointant vers ce groupe (déjà correcte grâce à la cascade décrémentée, pas une somme à
    recalculer ici). `group_leaf_ids` = salles-feuilles du groupe (classroom_closure.
    leaf_classroom_ids_under), calculé une fois à la construction du problème.
    """
    course_id: int
    demand_key: str
    group_id: int
    needed_count: int
    group_leaf_ids: List[int] = field(default_factory=list)


@planning_entity
@dataclass
class PlanningCourse:
    id: Annotated[int, PlanningId]
    duration_minutes: int
    subject_id: typing.Optional[int] = None
    teachers: List[PlanningTeacher] = field(default_factory=list)
    non_teaching_staffs: List[PlanningNonTeachingStaff] = field(default_factory=list)
    divisions: List[PlanningDivision] = field(default_factory=list)
    timeslot: Annotated[typing.Optional[PlanningTimeslot], PlanningVariable(value_range_provider_refs=['timeslotRange'], allows_unassigned=True)] = None
    is_pinned: Annotated[bool, PlanningPin] = False
    forbid_break_overlap: bool = False
    original_timeslot_id: typing.Optional[int] = None
    # Gel souple (course_placement_common.py, PlacementScope.soft_freeze) : semaine d'origine, et
    # pénalité « Frozen course moved » si le cours quitte son créneau ou sa semaine d'origine.
    original_week_type: typing.Optional[str] = None
    move_penalized: bool = False
    parent_id: typing.Optional[int] = None
    pedagogic_weight_total: float = 0.0
    # `classroom` n'est plus une @PlanningVariable de ce domaine (COURSE_PLACEMENT) — la salle
    # devient une ressource contrainte via leaf_classroom_ids/group_demands (voir plan salles
    # §2.1), résolue précisément dans le domaine séparé CLASSROOM_ASSIGNMENT (room_constraints.py).
    # Exigences sur salle-feuille précise, agrégées jusqu'au parent par la cascade de
    # CourseClassroomRequirement (course_classroom_requirement.py) — pas d'agrégation bespoke
    # nécessaire ici, une simple lecture directe des classroom_requirements du parent suffit.
    leaf_classroom_ids: List[int] = field(default_factory=list)
    
    # Alternance et parties de classe (US2)
    # week_type_range/week_type : voir Phase C, attribution_week_type_auto.md (Échanges 17-19).
    # Range scopé à l'ENTITÉ (contrairement à timeslotRange/classroomRange, scopés au problème
    # global) — vérifié possible par un spike dédié avant implémentation (Timefold 1.24.0b0 le
    # supporte nativement via un champ list[str] stocké, PAS une méthode calculée).
    # {"A","B"} pour tout cours dont le week_type BDD (c.week_type — pour un cours composé,
    # c'est l'agrégat _sync_parent_week_type de ses enfants) est A, B ou Q ; singleton = "W"
    # sinon. Grâce à la règle _sync_parent_week_type (un parent composé n'affiche A/B/Q QUE si
    # TOUS ses enfants partagent uniformément cette même valeur), un range libre est sûr même
    # pour un cours composé : la cascade au write-back (_write_back_course_placement) peut alors
    # reporter sans ambiguïté la lettre choisie à tous les enfants (voir Échange 18/19).
    # week_type=None pour un cours né Q : un spike dédié a confirmé qu'une valeur de départ hors
    # du range déclaré (ex: laisser "Q" alors que le range est ["A","B"]) n'est PAS réévaluée par
    # le solveur et peut rester bloquée telle quelle — None (comme timeslot/classroom ci-dessus)
    # est en revanche correctement pris en charge par la Construction Heuristic, avec un résultat
    # final identique, quelle que soit la valeur de départ légale choisie (même spike). Pour un
    # cours déjà résolu A/B, la valeur de départ reste sa valeur actuelle (point de départ naturel
    # pour la recherche, comme pour classroom — voir § 12.B d'architecture.md), pas None : rien
    # n'empêche le solveur de la faire quand même basculer si c'est meilleur.
    # @PlanningPin (is_pinned, ci-dessus) gèle cette variable exactement comme timeslot et
    # classroom, sans code dédié (vérifié par le même spike).
    week_type_range: Annotated[List[str], ValueRangeProvider(id='weekTypeRange')] = field(default_factory=lambda: ["W"])
    week_type: Annotated[typing.Optional[str], PlanningVariable(value_range_provider_refs=['weekTypeRange'])] = None
    class_part_ids: List[int] = field(default_factory=list)
    period_ids: List[int] = field(default_factory=list)
    period_mask: int = 0
    all_division_ids: List[int] = field(default_factory=list)
    is_full_class: bool = False
    # Élèves détachés du cours et de ses enfants (spec.md, « Élèves détachés ») : une ressource
    # comme une autre, voir detached_student_conflict.
    detached_students: List[PlanningDetachedStudent] = field(default_factory=list)
    # Demi-pension (BR-006) : profils d'élèves que ce cours concerne.
    half_board_profile_ids: List[int] = field(default_factory=list)
    # Sites distants (BR-007) : segments à plat [clé de ressource, décalage, durée, site (-1 :
    # inconnu), ...], relatifs au début du cours — miroir de `Course::site_segments` (domain.rs).
    site_segments: List[int] = field(default_factory=list)
    # Calcul par séance, étape 1 (lot 3 bis) : plages réelles d'un cours composé dont les séances
    # n'occupent pas tout le bloc, à plat [ressource, décalage, durée, semaine (0 : celle du cours,
    # 1 : A, 2 : B), ...] — par enseignant, et par classe (les séances qui la touchent). Lues par les
    # règles de trous seulement : la réservation reste le bloc entier. Miroir de
    # `Course::teacher_segments`/`audience_segments` (domain.rs).
    teacher_segments: List[int] = field(default_factory=list)
    division_segments: List[int] = field(default_factory=list)

@planning_solution
@dataclass
class PlanningTimetable:
    teachers: Annotated[List[PlanningTeacher], ProblemFactCollectionProperty]
    non_teaching_staffs: Annotated[List[PlanningNonTeachingStaff], ProblemFactCollectionProperty]
    divisions: Annotated[List[PlanningDivision], ProblemFactCollectionProperty]
    timeslots: Annotated[List[PlanningTimeslot], ProblemFactCollectionProperty, ValueRangeProvider(id='timeslotRange')]
    courses: Annotated[List[PlanningCourse], PlanningEntityCollectionProperty]
    class_part_links: Annotated[List[PlanningClassPartLink], ProblemFactCollectionProperty] = field(default_factory=list)
    preferences: Annotated[List[PlanningPreference], ProblemFactCollectionProperty] = field(default_factory=list)
    # Voir plan salles §2.1/§2.2 — remplace `classrooms`/`classroomRange` (salle plus une
    # PlanningVariable dans ce domaine).
    group_demands: Annotated[List[PlanningGroupDemand], ProblemFactCollectionProperty] = field(default_factory=list)
    resource_constraints: Annotated[List[PlanningResourceConstraint], ProblemFactCollectionProperty] = field(default_factory=list)
    course_to_course_constraints: Annotated[List[PlanningCourseToCourseConstraint], ProblemFactCollectionProperty] = field(default_factory=list)
    half_board_profiles: Annotated[List[PlanningHalfBoardProfile], ProblemFactCollectionProperty] = field(default_factory=list)
    half_board_days: Annotated[List[PlanningHalfBoardDay], ProblemFactCollectionProperty] = field(default_factory=list)
    site_resources: Annotated[List[PlanningSiteResource], ProblemFactCollectionProperty] = field(default_factory=list)
    # Vide jusqu'à la résolution. L'annotation, que lit jpyinterpreter pour typer le champ Java, reste
    # telle quelle (09-tests.md § M, quatrième lot) : pas d'`Optional` pour mypy.
    score: Annotated[HardMediumSoftScore, PlanningScoreMediumLong] = None  # type: ignore[assignment]


# --- RÈGLES DE CONTRAINTES ---
#
# Typage (mypy, 09-tests.md § M, quatrième lot). Les lambdas des flux sont typées par l'API Python de
# Timefold, complétée par un stub des génériques Java (tools/quality/stubs). Deux invariants que mypy
# ne peut pas suivre d'un lambda à l'autre sont marqués `# type: ignore[code]` sur la ligne même :
#   - « variables de planification renseignées (for_each) » : `for_each` ne garde que les entités
#     dont chaque variable de planification est renseignée (`timeslot`, `week_type` non vides) ;
#   - « None écarté par un filtre précédent du flux » : un `.filter(... is not None)` plus haut a
#     écarté la valeur vide, mais la lambda suivante ne le sait pas.
# Les annotations des classes de planification et des fonctions appelées depuis les flux ne sont
# PAS retouchées pour mypy (pas d'`Optional` ajouté) : jpyinterpreter les lit pour typer le code
# Java qu'il génère.

def weeks_overlap(w1: str, w2: str) -> bool:
    if w1 == "W" or w2 == "W":
        return True
    return w1 == w2


def time_to_minutes(time_str: str) -> int:
    parts = time_str.split(':')
    return int(parts[0]) * 60 + int(parts[1])


def periods_overlap(mask_a: int, mask_b: int) -> bool:
    if mask_a == 0 or mask_b == 0:
        return True
    return (mask_a & mask_b) != 0


@constraint_provider
def define_constraints(constraint_factory: ConstraintFactory) -> list[Constraint]:
    return [
        penalize_unassigned_course(constraint_factory),
        teacher_conflict(constraint_factory),
        non_teaching_staff_conflict(constraint_factory),
        detached_student_conflict(constraint_factory),
        leaf_classroom_conflict(constraint_factory),
        leaf_classroom_unsuited(constraint_factory),
        classroom_group_capacity(constraint_factory),
        division_conflict(constraint_factory),
        class_part_conflict(constraint_factory),
        group_link_conflict(constraint_factory),
        course_day_overflow(constraint_factory),
        course_break_overlap(constraint_factory),
        stability_penalty(constraint_factory),
        frozen_course_moved(constraint_factory),
        frozen_course_unplaced(constraint_factory),
        student_group_subject_variety(constraint_factory),
        teacher_time_efficiency(constraint_factory),
        division_time_efficiency(constraint_factory),
        division_gap_minimization(constraint_factory),
        division_gap_tolerance(constraint_factory),
        teacher_gap_minimization(constraint_factory),
        teacher_gap_tolerance(constraint_factory),
        resource_preference_hard(constraint_factory),
        resource_preference_soft_penalty(constraint_factory),
        resource_preference_soft_reward(constraint_factory),
        teacher_max_hours_per_day(constraint_factory),
        teacher_max_hours_per_am(constraint_factory),
        teacher_max_hours_per_pm(constraint_factory),
        teacher_only_one_half_day_per_day(constraint_factory),
        teacher_late_start_limit(constraint_factory),
        teacher_early_end_limit(constraint_factory),
        teacher_max_presence_days(constraint_factory),
        teacher_min_free_days(constraint_factory),
        teacher_max_worked_am(constraint_factory),
        teacher_max_worked_pm(constraint_factory),
        teacher_max_presence_hours_per_day(constraint_factory),
        teacher_min_free_half_days_per_week(constraint_factory),
        division_max_hours_per_day(constraint_factory),
        division_max_hours_per_am(constraint_factory),
        division_max_hours_per_pm(constraint_factory),
        division_max_pedagogic_weight_per_day(constraint_factory),
        division_max_pedagogic_weight_per_am(constraint_factory),
        division_max_pedagogic_weight_per_pm(constraint_factory),
        course_to_course_force_same_scope_mandatory(constraint_factory),
        course_to_course_force_same_scope_optional(constraint_factory),
        course_to_course_forbid_same_scope_mandatory(constraint_factory),
        course_to_course_forbid_same_scope_optional(constraint_factory),
        course_to_course_order_mandatory(constraint_factory),
        course_to_course_order_optional(constraint_factory),
        course_to_course_forbid_consecutive_mandatory(constraint_factory),
        course_to_course_forbid_consecutive_optional(constraint_factory),
        subject_default_incompatible_same_day(constraint_factory),
        subject_incompatible_same_half_day_mandatory(constraint_factory),
        subject_incompatible_same_half_day_optional(constraint_factory),
        subject_incompatible_same_day_mandatory(constraint_factory),
        subject_incompatible_same_day_optional(constraint_factory),
        subject_incompatible_two_consecutive_days_mandatory(constraint_factory),
        subject_incompatible_two_consecutive_days_optional(constraint_factory),
        subject_min_free_half_days_between_mandatory(constraint_factory),
        subject_min_free_half_days_between_optional(constraint_factory),
        subject_max_hours_per_day_mandatory(constraint_factory),
        subject_max_hours_per_day_optional(constraint_factory),
        subject_max_hours_per_half_day_mandatory(constraint_factory),
        subject_max_hours_per_half_day_optional(constraint_factory),
        subject_prevent_consecutive_mandatory(constraint_factory),
        subject_prevent_consecutive_optional(constraint_factory),
        subject_weekly_order_mandatory(constraint_factory),
        subject_weekly_order_optional(constraint_factory),
        subject_max_separation_successive_days_mandatory(constraint_factory),
        subject_max_separation_successive_days_optional(constraint_factory),
        subject_group_course_order_group_before_mandatory(constraint_factory),
        subject_group_course_order_group_before_optional(constraint_factory),
        subject_group_course_order_group_after_mandatory(constraint_factory),
        subject_group_course_order_group_after_optional(constraint_factory),
        subject_group_course_order_group_before_or_after_mandatory(constraint_factory),
        subject_group_course_order_group_before_or_after_optional(constraint_factory),
        subject_group_course_order_group_before_or_after_fortnight_mandatory(constraint_factory),
        subject_group_course_order_group_before_or_after_fortnight_optional(constraint_factory),
        division_half_board(constraint_factory),
        teacher_half_board(constraint_factory),
        half_board_capacity(constraint_factory),
        half_board_balance(constraint_factory),
        site_travel_time(constraint_factory),
        site_change_moment(constraint_factory),
        site_max_changes(constraint_factory),
    ]


def _courses_overlap_in_time(c1, c2):
    if c1.timeslot is None or c2.timeslot is None:
        return False
    start1 = c1.timeslot.minutes_from_midnight
    end1 = start1 + c1.duration_minutes
    start2 = c2.timeslot.minutes_from_midnight
    end2 = start2 + c2.duration_minutes
    return start1 < end2 and start2 < end1

def _check_teacher_overlap(c1, c2):
    for t1 in c1.teachers:
        for t2 in c2.teachers:
            if t1.id == t2.id:
                return True
    return False

# ==========================================
# 0. OVERCONSTRAINED PLANNING
# ==========================================

def penalize_unassigned_course(constraint_factory: ConstraintFactory) -> Constraint:
    """
    Overconstrained Planning : on autorise Timefold à ne pas placer un cours (timeslot=None)
    si le placer créerait un conflit dur (Hard Conflict).
    Pour éviter que l'algorithme ne laisse tous les cours non assignés, on applique une
    pénalité dure à chaque cours non assigné — délibérément la plus faible de tout le domaine
    (ONE_HARD, jamais bumpée), voir la note de politique juste en dessous : le non-assigné doit
    toujours rester l'option la MOINS coûteuse, pour que le solveur préfère systématiquement
    laisser un cours non placé plutôt que de violer n'importe quelle autre contrainte dure.
    """
    return (
        constraint_factory.for_each_including_unassigned(PlanningCourse)
        .filter(lambda c: getattr(c, 'timeslot', None) is None)
        .penalize(HardMediumSoftScore.ONE_HARD)
        .as_constraint("Pénaliser les cours non assignés (Overconstrained Planning)")
    )


# ==========================================
# 1. CONTRAINTES DURES (HardScore)
# ==========================================
# Politique de poids (revue complète) : toutes les contraintes dures de ce fichier sont en
# of_hard(1000), SAUF penalize_unassigned_course ci-dessus (ONE_HARD, jamais touchée — c'est la
# référence). Objectif : qu'un cours non placé coûte TOUJOURS strictement moins cher que n'importe
# quelle violation de contrainte dure, pour que le hill-climbing ait un gradient net vers "laisser
# non placé" plutôt qu'un mouvement latéral à score égal (voir l'historique de discussion : avant
# cette revue, seules leaf_classroom_unsuited/resource_preference_hard/course_break_overlap
# avaient ce traitement au cas par cas). Pour les contraintes à poids variable (ex:
# teacher_max_hours_per_day, pondérée par l'ampleur du dépassement × 10), seul le poids de base
# passe à of_hard(1000) — le multiplicateur par match (2ᵉ argument de .penalize) est inchangé, donc
# les proportions internes à chaque contrainte (1h de dépassement vs 3h) restent identiques,
# seulement mises à l'échelle globalement.

def course_day_overflow(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None)
        .filter(lambda course: course.timeslot.minutes_from_midnight + course.duration_minutes > course.timeslot.absolute_end_of_day)  # type: ignore[union-attr]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course day overflow")
    )

def _course_overlaps_break_boundary(course) -> bool:
    """Option "Ne pas chevaucher les récréations" (Course.forbid_break_overlap) : la récréation
    n'est qu'un instant (pas de durée stockée, voir SystemSetting), donc chevaucher signifie
    contenir strictement cet instant — un cours qui démarre ou finit pile dessus est autorisé."""
    if course.timeslot is None or not course.forbid_break_overlap:
        return False
    start = course.timeslot.minutes_from_midnight
    end = start + course.duration_minutes
    morning = course.timeslot.morning_break_minutes
    if morning is not None and start < morning < end:
        return True
    afternoon = course.timeslot.afternoon_break_minutes
    if afternoon is not None and start < afternoon < end:
        return True
    return False

def course_break_overlap(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(_course_overlaps_break_boundary)
        # of_hard(1000), pas ONE_HARD : même raisonnement que leaf_classroom_unsuited/
        # resource_preference_hard ci-dessus — à égalité stricte avec penalize_unassigned_course
        # (ONE_HARD), rien ne pousserait le solveur à préférer laisser le cours non placé plutôt
        # que de violer l'option "Ne pas chevaucher les récréations" quand c'est le seul créneau
        # disponible.
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course break overlap")
    )

def teacher_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(_check_teacher_overlap)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Teacher conflict")
    )

def _check_non_teaching_staff_overlap(c1, c2):
    for s1 in c1.non_teaching_staffs:
        for s2 in c2.non_teaching_staffs:
            if s1.id == s2.id:
                return True
    return False

def non_teaching_staff_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(_check_non_teaching_staff_overlap)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Non-teaching staff conflict")
    )

def _check_detached_student_overlap(c1, c2):
    """Même élève détaché dans les deux cours, ET périodes de ses deux lignes qui se recouvrent :
    la seule condition propre à cette ressource (un élève détaché de septembre à février dans un
    cours, puis de mars à juin dans un autre au même créneau, n'est pas en conflit)."""
    for s1 in c1.detached_students:
        for s2 in c2.detached_students:
            if s1.student_id == s2.student_id and s1.begin_day <= s2.end_day and s2.begin_day <= s1.end_day:
                return True
    return False

def detached_student_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    """
    Copie structurelle exacte de non_teaching_staff_conflict, dernier filtre seul changé. La règle
    de priorité reste hors du moteur : un cours où l'élève est détaché n'est jamais comparé aux
    cours de sa classe (ceux-ci ne portent pas l'élève dans detached_students).
    """
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(_check_detached_student_overlap)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Detached student conflict")
    )

def _check_leaf_classroom_overlap(c1, c2):
    """Intersection non vide entre les deux listes de salles-feuilles exigées — factorisée en
    fonction nommée (pas un lambda avec generator expression) : le traducteur bytecode Python->
    Java de Timefold (JPype/jpyinterpreter) échoue sur une comprehension imbriquée dans un lambda
    (ClassCastException PythonCell), le même problème ne se produit pas avec une fonction
    top-level classique — mêmes contraintes que _check_division_overlap ci-dessus."""
    for i in c1.leaf_classroom_ids:
        if i in c2.leaf_classroom_ids:
            return True
    return False


def leaf_classroom_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    """
    Remplace classroom_conflict — salle n'est plus une PlanningVariable, un cours peut porter
    PLUSIEURS exigences de salle-feuille précise (leaf_classroom_ids), donc pas de Joiners.equal
    possible sur une valeur scalaire : on filtre sur l'intersection des deux listes. Mêmes 5
    conditions de chevauchement que l'ancienne contrainte (voir plan salles §2.2).
    """
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(_check_leaf_classroom_overlap)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Leaf classroom conflict")
    )


def leaf_classroom_unsuited(constraint_factory: ConstraintFactory) -> Constraint:
    """
    Absorbe la part `resource_preference_hard` qui portait sur les salles (voir plan salles §2.2)
    : une salle-feuille précise frappée d'une préférence Unsuited pour le créneau/semaine/période
    du cours est une pénalité dure — _is_preference_violated ne gère plus jamais "Classroom"
    (voir plus bas), ce mirroir dédié le fait à sa place.

    ⚠️ `len(course.leaf_classroom_ids) > 0`, pas `bool(course.leaf_classroom_ids)` : constaté
    empiriquement en écrivant les tests dédiés (voir test_solver.py) que `bool()` appliqué à une
    liste Python à l'intérieur d'un lambda .filter() traduit par jpyinterpreter (Python->bytecode
    Java) évalue systématiquement à False, même liste non vide — la contrainte entière ne
    matchait jamais (0 résultat silencieux, aucune exception). `len(...) > 0` contourne le même
    problème que documenté pour PlanningClassroom.capacity plus haut : jpyinterpreter a des trous
    de couverture sur certains built-ins Python appliqués à des types collection.
    """
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None and len(course.leaf_classroom_ids) > 0)
        .join(
            PlanningPreference,
            Joiners.equal(lambda course: course.timeslot.id, lambda pref: pref.timeslot_id)  # type: ignore[union-attr]  # None écarté par un filtre précédent du flux
        )
        .filter(lambda course, pref: pref.resource_type == "Classroom" and pref.preference_level == "Unsuited"
                and weeks_overlap(course.week_type, pref.week_type) and periods_overlap(course.period_mask, pref.period_mask))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course, pref: pref.resource_id in course.leaf_classroom_ids)
        # of_hard(1000), pas ONE_HARD : sinon strictement à égalité avec penalize_unassigned_course
        # (ONE_HARD lui aussi) — le solveur n'aurait alors AUCUNE préférence entre "placer quand
        # même le cours sur cette salle-feuille Unsuited" et "ne pas le placer du tout", et
        # pourrait très bien converger sur le premier (constaté : un hill-climbing ne fait pas de
        # mouvement latéral à score égal, rien ne le pousse vers l'option pourtant voulue). 1000
        # domine tout cumul réaliste de cours non placés à l'échelle d'un établissement.
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Leaf classroom unsuited")
    )


def _cluster_group_capacity_excess(group_id, rows) -> int:
    """
    Python pur, appelé depuis classroom_group_capacity ci-dessous (voir plan salles §2.2a/b et
    les spikes validés `spike_group_capacity.py`/`spike_group_capacity_unsuited_3way.py`) :
    regroupe les (demand, course, unsuited_leaf_id_ou_-1) d'un même groupe en clusters de
    créneaux qui se chevauchent réellement (union-find sur les 5 conditions), puis compare, par
    cluster, la somme des needed_count à la capacité du groupe MOINS les salles-feuilles exclues
    par une préférence Unsuited applicable à ce cluster. Retourne le nombre de clusters en excès
    (pas juste 0/1) — la pénalité est appliquée une fois par créneau-groupe en excès, confirmé.
    """
    if not rows:
        return 0
    total_leaf_rooms = len(rows[0][0].group_leaf_ids)

    by_demand_key: dict[str, dict[str, typing.Any]] = {}
    for demand, course, unsuited_leaf_id in rows:
        if course.timeslot is None:
            continue
        entry = by_demand_key.setdefault(demand.demand_key, {"demand": demand, "course": course, "unsuited": set()})
        if unsuited_leaf_id != -1:
            entry["unsuited"].add(unsuited_leaf_id)

    entries = list(by_demand_key.values())
    n = len(entries)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    def overlap(e1, e2):
        c1, c2 = e1["course"], e2["course"]
        if c1.timeslot.day_of_week != c2.timeslot.day_of_week:
            return False
        if not weeks_overlap(c1.week_type, c2.week_type):
            return False
        if not periods_overlap(c1.period_mask, c2.period_mask):
            return False
        return _courses_overlap_in_time(c1, c2)

    for i in range(n):
        for j in range(i + 1, n):
            if overlap(entries[i], entries[j]):
                union(i, j)

    clusters: dict[int, dict[str, typing.Any]] = {}
    for i, e in enumerate(entries):
        root = find(i)
        c = clusters.setdefault(root, {"needed": 0, "unsuited": set()})
        c["needed"] += e["demand"].needed_count
        c["unsuited"] |= e["unsuited"]

    excess = 0
    for c in clusters.values():
        available = total_leaf_rooms - len(c["unsuited"])
        if c["needed"] > available:
            excess += 1
    return excess


def classroom_group_capacity(constraint_factory: ConstraintFactory) -> Constraint:
    """
    Cœur de la faisabilité des groupes (plan salles §2.2). Jointure à 3 (PlanningGroupDemand x
    PlanningCourse x PlanningPreference) validée par spike dédié : la préférence sentinelle
    (resource_id=-1, injectée une fois par _build_course_placement_problem) évite qu'une demande
    sans aucune salle Unsuited applicable disparaisse de la jointure (sinon jointure interne
    classique = perte de lignes).
    """
    return (
        constraint_factory.for_each(PlanningGroupDemand)
        .join(PlanningCourse, Joiners.equal(lambda d: d.course_id, lambda c: c.id))
        .filter(lambda d, c: c.timeslot is not None)
        .join(
            PlanningPreference,
            Joiners.filtering(lambda d, c, p: p.resource_id == -1 or (  # type: ignore[arg-type, misc]  # variables de planification renseignées (for_each)
                p.resource_type == "Classroom" and p.preference_level == "Unsuited"
                and p.resource_id in d.group_leaf_ids
                and p.timeslot_id == c.timeslot.id
                and weeks_overlap(c.week_type, p.week_type)
                and periods_overlap(c.period_mask, p.period_mask)
            ))
        )
        .group_by(
            lambda d, c, p: d.group_id,
            ConstraintCollectors.to_list(lambda d, c, p: (d, c, p.resource_id))
        )
        .filter(lambda group_id, rows: _cluster_group_capacity_excess(group_id, rows) > 0)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda group_id, rows: _cluster_group_capacity_excess(group_id, rows))
        .as_constraint("Classroom group capacity")
    )

def _check_division_overlap(c1, c2):
    for d1 in c1.divisions:
        for d2 in c2.divisions:
            if d1.id == d2.id:
                return True
    return False

def division_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(_check_division_overlap)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Division conflict")
    )

def _share_class_part(c1, c2) -> bool:
    # Boucle et `in`, comme group_link_conflict et _check_division_overlap : sous Timefold,
    # `class_part_ids` est une liste Java, que `set()` ne compare pas comme des entiers Python, et
    # le traducteur de fonctions refuse un générateur qui capture `c2`.
    for part in c1.class_part_ids:
        if part in c2.class_part_ids:
            return True
    return False


def class_part_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    """Deux cours qui contiennent une même partie de classe concernent les mêmes élèves : ils ne
    peuvent pas se chevaucher. Un cours de classe entière contient toutes les parties de sa classe
    (course_placement_common.py) ; la règle couvre donc un cours de classe et un cours de groupe de
    cette classe, et deux cours d'un même groupe — que `division_conflict` (classes directes) et
    `group_link_conflict` (parties de partitions DIFFÉRENTES) ne voyaient pas, une classe n'ayant
    qu'une partition (les seules langues de 6e) pouvant avoir un cours en même temps que sa barrette
    (architecture.md § 34.D). Une paire qui partage déjà une classe directe relève de
    `division_conflict` et n'est pas comptée deux fois. Miroir de `constraints.rs::class_part_conflict`."""
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(lambda course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda course1, course2: hierarchy_overlap(course1, course2))
        .filter(_courses_overlap_in_time)
        .filter(lambda course1, course2: _share_class_part(course1, course2) and not _check_division_overlap(course1, course2))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Class part conflict")
    )

def group_link_conflict(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningClassPartLink)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda link, course: link.class_part_a_id in course.class_part_ids or link.class_part_b_id in course.class_part_ids)
        )
        .join(
            PlanningCourse,
            Joiners.equal(lambda link, course1: course1.timeslot.id if course1.timeslot is not None else -1, lambda course2: course2.timeslot.id if course2.timeslot is not None else -2),
            Joiners.filtering(lambda link, course1, course2: course1.id < course2.id and (link.class_part_a_id in course2.class_part_ids or link.class_part_b_id in course2.class_part_ids))
        )
        .filter(lambda link, course1, course2: weeks_overlap(course1.week_type, course2.week_type))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda link, course1, course2: periods_overlap(course1.period_mask, course2.period_mask))
        .filter(lambda link, course1, course2: hierarchy_overlap(course1, course2))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Group link conflict")
    )

def stability_penalty(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.original_timeslot_id is not None and course.timeslot is not None and course.original_timeslot_id != (course.timeslot.id if course.timeslot is not None else -1))
        .penalize(HardMediumSoftScore.ONE_SOFT)
        .as_constraint("Minimize timetable disruption")
    )

def frozen_course_moved(constraint_factory: ConstraintFactory) -> Constraint:
    """Gel souple (placement d'une sélection, PlacementScope.soft_freeze) : un cours hors sélection
    qui quitte son créneau ou sa semaine d'origine coûte SOFT_FREEZE_MOVE_PENALTY au niveau des
    objectifs — jamais rentable pour un objectif, toujours accepté pour placer un cours de plus
    (niveau dur). Miroir de `constraints.rs::frozen_course_moved`."""
    return (
        constraint_factory.for_each_including_unassigned(PlanningCourse)
        .filter(lambda course: course.move_penalized and (
            (course.timeslot.id if course.timeslot is not None else None) != course.original_timeslot_id
            or course.week_type != course.original_week_type))
        .penalize(HardMediumSoftScore.of_medium(SOFT_FREEZE_MOVE_PENALTY))
        .as_constraint("Frozen course moved")
    )

def frozen_course_unplaced(constraint_factory: ConstraintFactory) -> Constraint:
    """Gel souple : un cours hors sélection ne finit jamais non placé — SOFT_FREEZE_UNPLACED_PENALTY
    au niveau dur, bien au-delà d'une infraction à une règle stricte. Miroir de
    `constraints.rs::frozen_course_unplaced`."""
    return (
        constraint_factory.for_each_including_unassigned(PlanningCourse)
        .filter(lambda course: course.move_penalized and course.timeslot is None)
        .penalize(HardMediumSoftScore.of_hard(SOFT_FREEZE_UNPLACED_PENALTY))
        .as_constraint("Frozen course unplaced")
    )

# teacher_room_stability supprimée — dépendait de `classroom`, plus une PlanningVariable ici.
# Son équivalent (limiter les déplacements de salle d'un même professeur) vit désormais dans le
# domaine CLASSROOM_ASSIGNMENT (room_constraints.py, §3.0 du plan salles).

def student_group_subject_variety(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.subject_id),
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(_back_to_back)
        .filter(_courses_share_division)
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Student group subject variety")
    )

def teacher_time_efficiency(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(_back_to_back)
        .filter(_courses_share_teacher)
        .reward(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Teacher time efficiency")
    )

def division_time_efficiency(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each_unique_pair(
            PlanningCourse,
            Joiners.equal(lambda course: course.timeslot.day_of_week if course.timeslot is not None else -1)
        )
        .filter(_back_to_back)
        .filter(_courses_share_division)
        .reward(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Division time efficiency")
    )


def resource_preference_hard(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None)
        .join(
            PlanningPreference,
            Joiners.equal(lambda course: course.timeslot.id, lambda pref: pref.timeslot_id)  # type: ignore[union-attr]  # None écarté par un filtre précédent du flux
        )
        .filter(lambda course, pref: pref.preference_level == "Unsuited" and weeks_overlap(course.week_type, pref.week_type) and periods_overlap(course.period_mask, pref.period_mask))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course, pref: _is_preference_violated(pref, course))
        # of_hard(1000), pas ONE_HARD : même raisonnement que leaf_classroom_unsuited ci-dessus —
        # sans ça, à égalité stricte avec penalize_unassigned_course (ONE_HARD), le solveur n'a
        # aucune préférence entre "placer quand même sur une ressource Unsuited (prof/division/
        # personnel)" et "ne pas placer le cours du tout". 1000 domine tout cumul réaliste.
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Resource unavailability (strict)")
    )


def resource_preference_soft_penalty(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None)
        .join(
            PlanningPreference,
            Joiners.equal(lambda course: course.timeslot.id, lambda pref: pref.timeslot_id)  # type: ignore[union-attr]  # None écarté par un filtre précédent du flux
        )
        .filter(lambda course, pref: pref.preference_level == "Undesirable" and weeks_overlap(course.week_type, pref.week_type) and periods_overlap(course.period_mask, pref.period_mask))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course, pref: _is_preference_violated(pref, course))
        .penalize(HardMediumSoftScore.of_medium(10))
        .as_constraint("Resource preference undesirable")
    )


def resource_preference_soft_reward(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None)
        .join(
            PlanningPreference,
            Joiners.equal(lambda course: course.timeslot.id, lambda pref: pref.timeslot_id)  # type: ignore[union-attr]  # None écarté par un filtre précédent du flux
        )
        .filter(lambda course, pref: pref.preference_level == "Preferred" and weeks_overlap(course.week_type, pref.week_type) and periods_overlap(course.period_mask, pref.period_mask))  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        .filter(lambda course, pref: _is_preference_violated(pref, course))
        .reward(HardMediumSoftScore.of_medium(10))
        .as_constraint("Resource preference preferred")
    )



def _courses_share_teacher(c1, c2):
    for t1 in c1.teachers:
        for t2 in c2.teachers:
            if t1.id == t2.id:
                return True
    return False

def _back_to_back(course1, course2) -> bool:
    """Deux cours placés bout à bout : l'un finit quand l'autre commence, quel que soit l'ordre de
    la paire (le jour est déjà joint). Comparer l'écart des débuts à la durée de `course1` ne
    marchait que pour deux cours de même durée. Miroir de `constraints.rs::back_to_back`."""
    if course1.timeslot is None or course2.timeslot is None:
        return False
    start1, start2 = course1.timeslot.minutes_from_midnight, course2.timeslot.minutes_from_midnight
    return start1 + course1.duration_minutes == start2 or start2 + course2.duration_minutes == start1

def _courses_share_division(c1, c2):
    for d1 in c1.all_division_ids:
        if d1 in c2.all_division_ids:
            return True
    return False

def _courses_match_rc_divisions(c1, c2, rc):
    """Vérifie si les deux cours partagent une division dans le périmètre de la contrainte.
    Si rc.division_ids est vide, on vérifie juste qu'ils partagent au moins une division (toutes classes).
    Sinon, on vérifie qu'ils partagent une division qui est dans la liste."""
    if len(rc.division_ids) == 0:
        return _courses_share_division(c1, c2)
    for d1 in c1.all_division_ids:
        if d1 in rc.division_ids:
            if d1 in c2.all_division_ids:
                return True
    return False

def _is_preference_violated(pref, course):
    if pref.resource_type == "Teacher":
        for t in course.teachers:
            if t.id == pref.resource_id:
                return True
        return False
    elif pref.resource_type == "Classroom":
        # `classroom` n'est plus une PlanningVariable de PlanningCourse dans ce domaine
        # (COURSE_PLACEMENT) — jamais déclenchée ici. Absorbée par leaf_classroom_unsuited (salle
        # précise) et classroom_group_capacity (groupe), voir plan salles §2.2.
        return False
    elif pref.resource_type == "Division":
        for d in course.divisions:
            if d.id == pref.resource_id:
                return True
        return False
    elif pref.resource_type == "Course":
        return course.id == pref.resource_id
    elif pref.resource_type == "NonTeachingStaff":
        for s in course.non_teaching_staffs:
            if s.id == pref.resource_id:
                return True
        return False
    return False


def _course_has_teacher(teacher, course):
    for t in course.teachers:
        if t.id == teacher.id:
            return True
    return False

def _course_has_division(division, course):
    for d in course.divisions:
        if d.id == division.id:
            return True
    return False


def _gap_minutes_for_single_week_view(rows: list, windows: typing.Optional[list] = None) -> int:
    """`rows` = liste de (day_of_week, minutes_from_midnight, duration_minutes) pour UNE seule
    semaine réelle (voir `_weekly_gap_minutes`). Pour chaque jour, le "trou" = temps non couvert
    entre le début du premier cours occupé et la fin du dernier cours occupé (les bords de
    journée — avant le premier cours, après le dernier — ne comptent jamais comme un trou, voir
    plan_migration_multi_solver.md annexe). Pas de traitement spécial pour la pause méridienne :
    GridDaySettings ne réserve aucune plage, et c'est justement le rôle de max_gap_hours_per_week
    d'absorber ce genre de trou "normal"."""
    by_day: dict = {}
    for day, start, duration in rows:
        by_day.setdefault(day, []).append((start, start + duration))
    total = 0
    for day, intervals in by_day.items():
        intervals.sort()
        merged: list[tuple[int, int]] = []
        for start, end in intervals:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        occupied = sum(end - start for start, end in merged)
        gap = (merged[-1][1] - merged[0][0]) - occupied
        # Demi-pension (BR-003, note) : le plus long service ouvert ce jour-là, entièrement libre et
        # situé entre le premier et le dernier cours, est déduit du trou. Miroir de
        # `gap_minutes_for_single_week_view_with_half_board` (constraints.rs).
        meal = 0
        for w_start, w_end, w_mask in _windows(windows):  # type: ignore[arg-type]  # _windows accepte None
            if w_mask & (1 << day) == 0 or w_start < merged[0][0] or w_end > merged[-1][1]:
                continue
            free = True
            for start, end in merged:
                if start < w_end and w_start < end:
                    free = False
            if free:
                meal = max(meal, w_end - w_start)
        total += max(gap - meal, 0)
    return total


def _windows(flat: list) -> list:
    """Fenêtres de demi-pension à plat [début, fin, masque, ...] -> [(début, fin, masque), ...].
    Boucles explicites, sans compréhension ni vérité de liste : la traduction Java de Timefold ne
    résout pas une fonction globale appelée depuis une expression génératrice, ni list.__bool__."""
    result = []
    if flat is None:
        return result
    i = 0
    while i + 2 < len(flat):
        result.append((flat[i], flat[i + 1], flat[i + 2]))
        i += 3
    return result


def _occupied_minutes_in(intervals: list, start: int, end: int) -> int:
    clipped = []
    for s, e in intervals:
        lo = max(s, start)
        hi = min(e, end)
        if lo < hi:
            clipped.append((lo, hi))
    clipped.sort()
    total = 0
    cursor = -1
    for lo, hi in clipped:
        frm = max(lo, cursor)
        if hi > frm:
            total += hi - frm
        cursor = max(cursor, hi)
    return total


def _half_board_penalty(rows: list, flat_windows: list, step: int) -> int:
    """
    Pénalité de la règle 1 de la demi-pension (spec.md BR-006) pour une ressource, en points hard :
    `rows` = (jour, début, durée, semaine, masque de périodes) de ses cours placés. Pour chaque jour
    qui a un service la concernant, chaque tranche de calendrier et chaque semaine réelle, on retient
    le service le moins occupé ; on garde la pire tranche et la pire semaine, arrondies au pas
    horaire supérieur : 1000 points par pas. Miroir de `half_board_penalty` (constraints.rs).
    """
    windows = _windows(flat_windows)
    if len(windows) == 0 or len(rows) == 0:
        return 0
    step = max(step, 1)
    bits = []
    for row in rows:
        if row[4] != 0:
            for b in range(63):
                if row[4] & (1 << b) != 0 and b not in bits:
                    bits.append(b)
    slices = []
    for b in bits:
        slices.append(b)
    if len(slices) == 0:
        slices.append(-1)
    total = 0
    for day in range(1, 8):
        day_windows = []
        for w in windows:
            if w[2] & (1 << day) != 0:
                day_windows.append(w)
        if len(day_windows) == 0:
            continue
        worst = 0
        for week in ("A", "B"):
            for bit in slices:
                present = []
                for r in rows:
                    if r[0] == day and weeks_overlap(r[3], week) and (bit < 0 or r[4] == 0 or r[4] & (1 << bit) != 0):
                        present.append((r[1], r[1] + r[2]))
                least = -1
                for w in day_windows:
                    occupied = _occupied_minutes_in(present, w[0], w[1])
                    if least < 0 or occupied < least:
                        least = occupied
                worst = max(worst, least)
        total += ((worst + step - 1) // step) * 1000
    return total


def _site_travel_between(flat_travels: list, x: int, y: int) -> tuple:
    """Ligne de trajet entre deux sites, dans un sens ou dans l'autre : (durée, aux pauses) ; sans
    ligne, (0, False). Miroir de `site_travel_between` (constraints.rs)."""
    a = min(x, y)
    b = max(x, y)
    i = 0
    while i + 3 < len(flat_travels):
        if flat_travels[i] == a and flat_travels[i + 1] == b:
            return (flat_travels[i + 2], flat_travels[i + 3] != 0)
        i += 4
    return (0, False)


def _site_chain_day(sessions: list, flat_travels: list, pauses: list, step: int) -> tuple:
    """Une journée réelle d'une ressource : `sessions` = (début, fin, site). Retourne (points de
    délai, points de moment, changements de site). Miroir de `site_chain_day` (constraints.rs)."""
    delay = 0
    moment = 0
    changes = 0
    for c1 in sessions:
        next_start = -1
        for s in sessions:
            if s[0] >= c1[1] and (next_start < 0 or s[0] < next_start):
                next_start = s[0]
        if next_start < 0:
            continue
        for c2 in sessions:
            if c2[0] != next_start:
                continue
            if c1[2] < 0 or c2[2] < 0 or c1[2] == c2[2]:
                continue
            changes += 1
            travel = _site_travel_between(flat_travels, c1[2], c2[2])
            gap = c2[0] - c1[1]
            if gap < travel[0]:
                delay += ((travel[0] - gap + step - 1) // step) * 1000
            if travel[1]:
                at_pause = False
                for p in pauses:
                    if c1[1] <= p and p <= c2[0]:
                        at_pause = True
                if not at_pause:
                    moment += 1000
    return (delay, moment, changes)


def _site_chain_penalties(rows: list, flat_travels: list, pauses: list, step: int) -> tuple:
    """
    Règle 1 des sites distants (spec.md BR-007) pour une ressource, en points hard : (délai,
    moment). `rows` = (jour, début du cours, segments [(décalage, durée, site)], semaine, masque de
    périodes). Pire semaine et pire tranche de chaque jour, somme sur les jours. Miroir de
    `site_chain_penalties` (constraints.rs).
    """
    if len(rows) == 0:
        return (0, 0)
    step = max(step, 1)
    bits = []
    for row in rows:
        if row[4] != 0:
            for b in range(63):
                if row[4] & (1 << b) != 0 and b not in bits:
                    bits.append(b)
    slices = []
    for b in bits:
        slices.append(b)
    if len(slices) == 0:
        slices.append(-1)
    total_delay = 0
    total_moment = 0
    for day in range(1, 8):
        has_day = False
        for r in rows:
            if r[0] == day:
                has_day = True
        if not has_day:
            continue
        worst_delay = 0
        worst_moment = 0
        for week in ("A", "B"):
            for bit in slices:
                sessions = []
                for r in rows:
                    if r[0] == day and weeks_overlap(r[3], week) and (bit < 0 or r[4] == 0 or r[4] & (1 << bit) != 0):
                        for seg in r[2]:
                            sessions.append((r[1] + seg[0], r[1] + seg[0] + seg[1], seg[2]))
                result = _site_chain_day(sessions, flat_travels, pauses, step)
                worst_delay = max(worst_delay, result[0])
                worst_moment = max(worst_moment, result[1])
        total_delay += worst_delay
        total_moment += worst_moment
    return (total_delay, total_moment)


def _site_segments_of(flat_segments: list, key: int) -> list:
    """Segments d'une ressource dans un cours : [(décalage, durée, site)]."""
    result = []
    i = 0
    while i + 3 < len(flat_segments):
        if flat_segments[i] == key:
            result.append((flat_segments[i + 1], flat_segments[i + 2], flat_segments[i + 3]))
        i += 4
    return result


def _course_has_site_segment(resource, course) -> bool:
    segments = course.site_segments
    i = 0
    while i + 3 < len(segments):
        if segments[i] == resource.id:
            return True
        i += 4
    return False


def _site_resource_has_breaks(resource) -> bool:
    travels = resource.travels
    i = 0
    while i + 3 < len(travels):
        if travels[i + 3] != 0:
            return True
        i += 4
    return False


def site_travel_time(constraint_factory: ConstraintFactory) -> Constraint:
    """Sites distants, règle 1, délai (spec.md BR-007) : entre deux cours qui se suivent sur deux
    sites, au moins le temps de trajet. Miroir de `site_travel_time` (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningSiteResource)
        .join(PlanningCourse, Joiners.filtering(_course_has_site_segment))
        .filter(lambda resource, course: course.timeslot is not None)
        .group_by(
            lambda resource, course: resource.id,
            ConstraintCollectors.to_list(lambda resource, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight,
                 _site_segments_of(course.site_segments, resource.id), course.week_type, course.period_mask))
        )
        .join(PlanningSiteResource, Joiners.equal(lambda resource_id, rows: resource_id, lambda resource: resource.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda resource_id, rows, resource: _site_chain_penalties(rows, resource.travels, resource.pauses, resource.step)[0])
        .as_constraint("Site travel time")
    )


def site_change_moment(constraint_factory: ConstraintFactory) -> Constraint:
    """Sites distants, règle 1, moment : un changement permis « aux pauses » seulement exige qu'une
    pause tombe entre les deux cours. Miroir de `site_change_moment` (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningSiteResource)
        .filter(_site_resource_has_breaks)
        .join(PlanningCourse, Joiners.filtering(_course_has_site_segment))
        .filter(lambda resource, course: course.timeslot is not None)
        .group_by(
            lambda resource, course: resource.id,
            ConstraintCollectors.to_list(lambda resource, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight,
                 _site_segments_of(course.site_segments, resource.id), course.week_type, course.period_mask))
        )
        .join(PlanningSiteResource, Joiners.equal(lambda resource_id, rows: resource_id, lambda resource: resource.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda resource_id, rows, resource: _site_chain_penalties(rows, resource.travels, resource.pauses, resource.step)[1])
        .as_constraint("Site change moment")
    )


def _site_max_changes_penalty(rows: list, max_per_day, max_per_week) -> int:
    """
    Règle 2 des sites distants (spec.md BR-007) pour une ressource, en points hard : 1000 points par
    changement de site au-delà du maximum par jour (pire semaine et pire tranche de chaque jour,
    somme sur les jours) et au-delà du maximum par semaine (pire total). Miroir de
    `site_max_changes_penalty` (constraints.rs).
    """
    if len(rows) == 0 or (max_per_day is None and max_per_week is None):
        return 0
    bits = []
    for row in rows:
        if row[4] != 0:
            for b in range(63):
                if row[4] & (1 << b) != 0 and b not in bits:
                    bits.append(b)
    slices = []
    for b in bits:
        slices.append(b)
    if len(slices) == 0:
        slices.append(-1)
    worst_by_day = [0, 0, 0, 0, 0, 0, 0, 0]
    worst_week = 0
    for week in ("A", "B"):
        for bit in slices:
            week_total = 0
            for day in range(1, 8):
                sessions = []
                for r in rows:
                    if r[0] == day and weeks_overlap(r[3], week) and (bit < 0 or r[4] == 0 or r[4] & (1 << bit) != 0):
                        for seg in r[2]:
                            sessions.append((r[1] + seg[0], r[1] + seg[0] + seg[1], seg[2]))
                changes = _site_chain_day(sessions, [], [], 1)[2]
                week_total += changes
                if max_per_day is not None:
                    worst_by_day[day] = max(worst_by_day[day], changes - max_per_day)
            if max_per_week is not None:
                worst_week = max(worst_week, week_total - max_per_week)
    total = worst_week
    for excess in worst_by_day:
        total += excess
    return total * 1000


def _site_resource_has_maximum(resource) -> bool:
    return resource.max_changes_per_day is not None or resource.max_changes_per_week is not None


def site_max_changes(constraint_factory: ConstraintFactory) -> Constraint:
    """Sites distants, règle 2 (spec.md BR-007) : le nombre de changements de site d'une ressource ne
    dépasse ni son maximum par jour, ni son maximum par semaine. Miroir de `site_max_changes`
    (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningSiteResource)
        .filter(_site_resource_has_maximum)
        .join(PlanningCourse, Joiners.filtering(_course_has_site_segment))
        .filter(lambda resource, course: course.timeslot is not None)
        .group_by(
            lambda resource, course: resource.id,
            ConstraintCollectors.to_list(lambda resource, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight,
                 _site_segments_of(course.site_segments, resource.id), course.week_type, course.period_mask))
        )
        .join(PlanningSiteResource, Joiners.equal(lambda resource_id, rows: resource_id, lambda resource: resource.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda resource_id, rows, resource: _site_max_changes_penalty(rows, resource.max_changes_per_day, resource.max_changes_per_week))
        .as_constraint("Site max changes")
    )


def _weekly_gap_minutes(rows: list, windows: typing.Optional[list] = None) -> int:
    """`rows` = liste de (day_of_week, minutes_from_midnight, duration_minutes, week_type) pour
    TOUS les cours occupés d'une ressource (division ou prof). Un cours "W" vit dans les deux
    semaines réelles (A et B, voir `weeks_overlap`) ; un cours "A"/"B" ne vit QUE dans la sienne —
    mélanger aveuglément les deux créerait un trou fictif (ou une fausse incitation à regrouper sur
    le même créneau deux cours qui ne coexistent JAMAIS en réalité, piège rencontré avec
    `test_solver_respects_week_specific_preferences`). On calcule donc le trou de chaque semaine
    réelle séparément (vue "A" = cours dont la semaine chevauche A, vue "B" = idem pour B) et on
    retient la PIRE des deux. Si rien n'alterne (tout en "W", cas courant), les deux vues sont
    identiques au résultat d'avant cette prise en compte — aucun changement de comportement."""
    gap_a = _gap_minutes_for_single_week_view(
        [(day, start, duration) for day, start, duration, week_type in rows if weeks_overlap(week_type, "A")], windows)
    gap_b = _gap_minutes_for_single_week_view(
        [(day, start, duration) for day, start, duration, week_type in rows if weeks_overlap(week_type, "B")], windows)
    return max(gap_a, gap_b)


def _gap_rows(course, flat_segments: list, key: int) -> list:
    """Lignes (jour, début, durée, semaine) d'une ressource dans un cours placé : ses plages réelles
    (calcul par séance, étape 1 : `teacher_segments`/`division_segments`), sinon le bloc entier —
    miroir de `teacher_gap_rows`/`division_gap_rows` (constraints.rs)."""
    day = course.timeslot.day_of_week
    start = course.timeslot.minutes_from_midnight
    if len(flat_segments) == 0:
        return [(day, start, course.duration_minutes, course.week_type)]
    rows = []
    i = 0
    while i + 3 < len(flat_segments):
        if flat_segments[i] == key:
            code = flat_segments[i + 3]
            week = course.week_type if code == 0 else ("A" if code == 1 else "B")
            rows.append((day, start + flat_segments[i + 1], flat_segments[i + 2], week))
        i += 4
    if len(rows) == 0:
        rows.append((day, start, course.duration_minutes, course.week_type))
    return rows


def _weekly_gap_minutes_of_courses(rows_by_course: list, windows: typing.Optional[list] = None) -> int:
    """`_weekly_gap_minutes` sur les lignes de chaque cours (`_gap_rows`), mises bout à bout."""
    rows = []
    for course_rows in rows_by_course:
        for row in course_rows:
            rows.append(row)
    return _weekly_gap_minutes(rows, windows)


def division_gap_minimization(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None)
        .group_by(
            lambda division, course: division.id,
            ConstraintCollectors.to_list(lambda division, course: _gap_rows(course, course.division_segments, division.id))
        )
        # Fenêtres de demi-pension de la ressource (repas déduit du trou, BR-003) : relues sur le
        # fait lui-même, que le regroupement par id ne transporte pas.
        .join(PlanningDivision, Joiners.equal(lambda division_id, rows: division_id, lambda division: division.id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM, lambda division_id, rows, division: _weekly_gap_minutes_of_courses(rows, division.half_board_windows))
        .as_constraint("Division gap minimization")
    )

def division_gap_tolerance(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None)
        .group_by(
            lambda division, course: division.id,
            ConstraintCollectors.to_list(lambda division, course: _gap_rows(course, course.division_segments, division.id))
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda division_id, rows: "Division", lambda rc: rc.resource_type),
            Joiners.equal(lambda division_id, rows: division_id, lambda rc: rc.resource_id)
        )
        .join(PlanningDivision, Joiners.equal(lambda division_id, rows, rc: division_id, lambda division: division.id))
        .filter(lambda division_id, rows, rc, division: _weekly_gap_minutes_of_courses(rows, division.half_board_windows) > rc.max_gap_hours_per_week * 60)
        .penalize(HardMediumSoftScore.of_medium(10),
                  lambda division_id, rows, rc, division: _weekly_gap_minutes_of_courses(rows, division.half_board_windows) - rc.max_gap_hours_per_week * 60)
        .as_constraint("Division gap tolerance")
    )

def teacher_gap_minimization(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_list(lambda teacher, course: _gap_rows(course, course.teacher_segments, teacher.id))
        )
        # Fenêtres de demi-pension de la ressource (repas déduit du trou, BR-003) : relues sur le
        # fait lui-même, que le regroupement par id ne transporte pas.
        .join(PlanningTeacher, Joiners.equal(lambda teacher_id, rows: teacher_id, lambda teacher: teacher.id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM, lambda teacher_id, rows, teacher: _weekly_gap_minutes_of_courses(rows, teacher.half_board_windows))
        .as_constraint("Teacher gap minimization")
    )

def teacher_gap_tolerance(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_list(lambda teacher, course: _gap_rows(course, course.teacher_segments, teacher.id))
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, rows: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, rows: teacher_id, lambda rc: rc.resource_id)
        )
        .join(PlanningTeacher, Joiners.equal(lambda teacher_id, rows, rc: teacher_id, lambda teacher: teacher.id))
        .filter(lambda teacher_id, rows, rc, teacher: _weekly_gap_minutes_of_courses(rows, teacher.half_board_windows) > rc.max_gap_hours_per_week * 60)
        .penalize(HardMediumSoftScore.of_medium(10),
                  lambda teacher_id, rows, rc, teacher: _weekly_gap_minutes_of_courses(rows, teacher.half_board_windows) - rc.max_gap_hours_per_week * 60)
        .as_constraint("Teacher gap tolerance")
    )


def _course_concerns_profile(profile, course):
    return profile.id in course.half_board_profile_ids


def division_half_board(constraint_factory: ConstraintFactory) -> Constraint:
    """Demi-pension, règle 1, pour les classes (spec.md BR-006) : chaque profil d'élèves doit avoir,
    chaque jour, un service libre. Miroir de `division_half_board` (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningHalfBoardProfile)
        .join(PlanningCourse, Joiners.filtering(_course_concerns_profile))
        .filter(lambda profile, course: course.timeslot is not None)
        .group_by(
            lambda profile, course: profile.id,
            ConstraintCollectors.to_list(lambda profile, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.period_mask))
        )
        .join(PlanningHalfBoardProfile, Joiners.equal(lambda profile_id, rows: profile_id, lambda profile: profile.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda profile_id, rows, profile: _half_board_penalty(rows, profile.half_board_windows, profile.half_board_step))
        .as_constraint("Division half board")
    )


def teacher_half_board(constraint_factory: ConstraintFactory) -> Constraint:
    """Demi-pension, règle 1, pour les enseignants : même règle, sur les services qui accueillent
    les enseignants. Miroir de `teacher_half_board` (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningTeacher)
        .filter(lambda teacher: len(teacher.half_board_windows) > 0)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_list(lambda teacher, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.period_mask))
        )
        .join(PlanningTeacher, Joiners.equal(lambda teacher_id, rows: teacher_id, lambda teacher: teacher.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda teacher_id, rows, teacher: _half_board_penalty(rows, teacher.half_board_windows, teacher.half_board_step))
        .as_constraint("Teacher half board")
    )


def _half_board_unplaced(units: list, capacities: list) -> int:
    """Élèves sans place (flot maximal par coupe minimale sur les ensembles de services), unités sans
    service libre exclues. Miroir de `half_board_unplaced` (constraints.rs)."""
    k = min(len(capacities), 16)
    total = 0
    for seats, free in units:
        if free != 0:
            total += seats
    best = total
    for subset in range(1 << k):
        cut = 0
        for i in range(k):
            if subset & (1 << i) != 0:
                cut += 10 ** 15 if capacities[i] < 0 else capacities[i]
        for seats, free in units:
            if free != 0 and free & ~subset != 0:
                cut += seats
        best = min(best, cut)
    return total - best


def _half_board_seats(flat_seats: list) -> list:
    seats = []
    i = 0
    while i + 1 < len(flat_seats):
        seats.append((flat_seats[i], flat_seats[i + 1]))
        i += 2
    return seats


def _half_board_day_units(rows: list, windows: list, seats: list) -> list:
    """Unités (places, masque des services libres) de chaque semaine réelle et de chaque tranche d'UN
    jour, communes à la règle 2 et à l'équilibrage. Miroir de `half_board_day_units` (constraints.rs).
    Boucles simples : voir `_windows`."""
    bits = []
    for row in rows:
        if row[4] != 0:
            for b in range(63):
                if row[4] & (1 << b) != 0 and b not in bits:
                    bits.append(b)
    slices = []
    for b in bits:
        slices.append(b)
    if len(slices) == 0:
        slices.append(-1)
    result = []
    for week in ("A", "B"):
        for bit in slices:
            present = []
            for r in rows:
                if weeks_overlap(r[3], week) and (bit < 0 or r[4] == 0 or r[4] & (1 << bit) != 0):
                    present.append(r)
            units = []
            for profile_id, count in seats:
                free = 0
                for index in range(min(len(windows), 16)):
                    w = windows[index]
                    busy = False
                    for r in present:
                        if profile_id in r[0] and r[1] < w[1] and w[0] < r[1] + r[2]:
                            busy = True
                    if not busy:
                        free |= 1 << index
                units.append((count, free))
            result.append(units)
    return result


def _half_board_capacity_penalty(rows: list, flat_windows: list, flat_seats: list) -> int:
    """
    Pénalité de la règle 2 de la demi-pension (capacité) pour UN jour, en points hard : `rows` =
    (profils du cours, début, durée, semaine, masque de périodes). Pire semaine et pire tranche,
    1000 points par élève sans place. Miroir de `half_board_capacity_penalty` (constraints.rs).
    """
    windows = _windows(flat_windows)
    seats = _half_board_seats(flat_seats)
    limited = False
    for w in windows:
        if w[2] >= 0:
            limited = True
    if not limited or len(seats) == 0:
        return 0
    capacities = []
    for w in windows:
        capacities.append(w[2])
    worst = 0
    for units in _half_board_day_units(rows, windows, seats):
        worst = max(worst, _half_board_unplaced(units, capacities))
    return worst * 1000


def _half_board_min_max_load(units: list, capacities: list, low: int) -> int:
    """Charge du service le plus rempli dans la répartition la plus égale possible, sans laisser plus
    d'élèves sans place que la règle 2 seule. Miroir de `half_board_min_max_load` (constraints.rs)."""
    total = 0
    for seats, free in units:
        if free != 0:
            total += seats
    base = _half_board_unplaced(units, capacities)
    lo = min(low, total)
    hi = total
    while lo < hi:
        mid = lo + (hi - lo) // 2
        capped = []
        for cap in capacities:
            capped.append(mid if cap < 0 else min(cap, mid))
        if _half_board_unplaced(units, capped) <= base:
            hi = mid
        else:
            lo = mid + 1
    return lo


def _half_board_balance_excess(units: list, capacities: list) -> int:
    """Écart à l'équilibre d'une semaine et d'une tranche. Miroir de `half_board_balance_excess`
    (constraints.rs)."""
    k = min(len(capacities), 16)
    total = 0
    for seats, free in units:
        if free != 0:
            total += seats
    if k < 2 or total == 0:
        return 0
    all_free = (1 << k) - 1
    ideal_units = []
    for seats, free in units:
        ideal_units.append((seats, all_free if free != 0 else 0))
    even = (total + k - 1) // k
    ideal = _half_board_min_max_load(ideal_units, capacities, even)
    reached = _half_board_min_max_load(units, capacities, even)
    return max(reached - ideal, 0)


# Poids de l'équilibrage, en points medium par élève au-delà de l'équilibre (HALF_BOARD_BALANCE_WEIGHT,
# constraints.rs) ; recopié tel quel dans `_half_board_balance_penalty` (traduction Timefold).
HALF_BOARD_BALANCE_WEIGHT = 2


def _half_board_balance_penalty(rows: list, flat_windows: list, flat_seats: list) -> int:
    """Pénalité de l'équilibrage des services pour UN jour, en points medium : pire semaine et pire
    tranche, 2 points par élève au-delà de l'équilibre. Miroir de `half_board_balance_penalty`
    (constraints.rs)."""
    windows = _windows(flat_windows)
    seats = _half_board_seats(flat_seats)
    if len(windows) < 2 or len(seats) == 0:
        return 0
    capacities = []
    for w in windows:
        capacities.append(w[2])
    worst = 0
    for units in _half_board_day_units(rows, windows, seats):
        worst = max(worst, _half_board_balance_excess(units, capacities))
    return worst * 2


def half_board_capacity(constraint_factory: ConstraintFactory) -> Constraint:
    """Demi-pension, règle 2 (capacité), regroupée par jour. Miroir de `half_board_capacity`
    (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningHalfBoardDay)
        .join(PlanningCourse, Joiners.filtering(lambda day, course: course.timeslot is not None
                                                and course.timeslot.day_of_week == day.day
                                                and len(course.half_board_profile_ids) > 0))
        .group_by(
            lambda day, course: day.id,
            ConstraintCollectors.to_list(lambda day, course:  # type: ignore[arg-type, misc]  # None écarté par un filtre précédent du flux
                (course.half_board_profile_ids, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.period_mask))
        )
        .join(PlanningHalfBoardDay, Joiners.equal(lambda day_id, rows: day_id, lambda day: day.id))
        .penalize(HardMediumSoftScore.ONE_HARD,
                  lambda day_id, rows, day: _half_board_capacity_penalty(rows, day.windows, day.seats))
        .as_constraint("Half board capacity")
    )


def half_board_balance(constraint_factory: ConstraintFactory) -> Constraint:
    """Demi-pension, équilibrage des services (paramètre HALF_BOARD_BALANCE), regroupé par jour,
    préférence souple. Miroir de `half_board_balance` (constraints.rs)."""
    return (
        constraint_factory.for_each(PlanningHalfBoardDay)
        .filter(lambda day: day.balance)
        .join(PlanningCourse, Joiners.filtering(lambda day, course: course.timeslot is not None
                                                and course.timeslot.day_of_week == day.day
                                                and len(course.half_board_profile_ids) > 0))
        .group_by(
            lambda day, course: day.id,
            ConstraintCollectors.to_list(lambda day, course:  # type: ignore[arg-type, misc]  # None écarté par un filtre précédent du flux
                (course.half_board_profile_ids, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.period_mask))
        )
        .join(PlanningHalfBoardDay, Joiners.equal(lambda day_id, rows: day_id, lambda day: day.id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM,
                  lambda day_id, rows, day: _half_board_balance_penalty(rows, day.windows, day.seats))
        .as_constraint("Half board balance")
    )


# --- Règles saisissables longtemps ignorées par les deux moteurs (tests :
# backend/tests/test_unenforced_constraints.py). Lignes `rows` : (jour, début, durée, semaine,
# césure midi) ; chaque semaine réelle (A, B) est évaluée séparément, la pire est retenue —
# même principe que `_weekly_gap_minutes` : un cours "W" vit dans les deux semaines, un cours
# "A"/"B" dans la sienne seulement.

def _rows_for_week(rows: list, week: str) -> list:
    return [row for row in rows if weeks_overlap(row[3], week)]


def _presence_excess_minutes(rows: list, max_hours: float) -> int:
    """Somme, sur les jours de la semaine, du dépassement de l'amplitude de présence (fin du
    dernier cours − début du premier) au-delà de `max_hours`. Pire des deux semaines réelles."""
    limit = int(round(max_hours * 60))
    worst = 0
    for week in ("A", "B"):
        bounds: dict[int, tuple[int, int]] = {}
        for day, start, duration, _week_type, _noon in _rows_for_week(rows, week):
            low, high = bounds.get(day, (start, start + duration))
            bounds[day] = (min(low, start), max(high, start + duration))
        excess = 0
        for low, high in bounds.values():
            if high - low > limit:
                excess += high - low - limit
        worst = max(worst, excess)
    return worst


def _missing_free_half_days(rows: list, min_free: int, grid_day_count: int) -> int:
    """Demi-journées libres manquantes : la semaine compte 2 demi-journées par jour de grille ;
    une demi-journée est occupée dès qu'un cours y commence. Pire des deux semaines réelles."""
    worst = 0
    for week in ("A", "B"):
        worked = set()
        for day, start, _duration, _week_type, noon in _rows_for_week(rows, week):
            worked.add((day, start < noon))
        worst = max(worst, min_free - (2 * grid_day_count - len(worked)))
    return worst


def teacher_max_presence_hours_per_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_list(lambda teacher, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.timeslot.noon_boundary_minutes))
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, rows: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, rows: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, rows, rc: rc.max_presence_hours_per_day is not None
                and _presence_excess_minutes(rows, rc.max_presence_hours_per_day) > 0)
        .penalize(HardMediumSoftScore.of_hard(1000),
                  lambda teacher_id, rows, rc: _presence_excess_minutes(rows, rc.max_presence_hours_per_day))  # type: ignore[arg-type]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max presence hours per day")
    )

def teacher_min_free_half_days_per_week(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_list(lambda teacher, course:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.timeslot.noon_boundary_minutes))
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, rows: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, rows: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, rows, rc: rc.min_free_half_days_per_week is not None
                and _missing_free_half_days(rows, rc.min_free_half_days_per_week, rc.grid_day_count) > 0)
        .penalize(HardMediumSoftScore.of_hard(1000),
                  lambda teacher_id, rows, rc: _missing_free_half_days(rows, rc.min_free_half_days_per_week, rc.grid_day_count) * 10)  # type: ignore[arg-type]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher min free half days per week")
    )

def teacher_max_hours_per_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            lambda teacher, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, day, count: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, day, count: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, day, count, rc: rc.max_hours_per_day is not None and count > rc.max_hours_per_day)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, day, count, rc: int((count - rc.max_hours_per_day) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max hours per day")
    )

def teacher_max_hours_per_am(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None and _is_morning(course.timeslot))
        .group_by(
            lambda teacher, course: teacher.id,
            lambda teacher, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, day, count: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, day, count: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, day, count, rc: rc.max_hours_per_am is not None and count > rc.max_hours_per_am)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, day, count, rc: int((count - rc.max_hours_per_am) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max hours per morning")
    )

def teacher_max_hours_per_pm(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None and (not _is_morning(course.timeslot)))
        .group_by(
            lambda teacher, course: teacher.id,
            lambda teacher, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, day, count: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, day, count: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, day, count, rc: rc.max_hours_per_pm is not None and count > rc.max_hours_per_pm)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, day, count, rc: int((count - rc.max_hours_per_pm) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max hours per afternoon")
    )

def teacher_only_one_half_day_per_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            lambda teacher, course: course.timeslot.day_of_week,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .filter(lambda teacher_id, day, timeslots_set: any(ts.minutes_from_midnight < ts.noon_boundary_minutes for ts in timeslots_set) and any(ts.minutes_from_midnight >= ts.noon_boundary_minutes for ts in timeslots_set))
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, day, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, day, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, day, timeslots_set, rc: rc.only_one_half_day_per_day)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Teacher only one half day per day")
    )

def teacher_late_start_limit(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.late_start_time is not None and rc.late_start_days_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight < time_to_minutes(rc.late_start_time)}) > (5 - rc.late_start_days_per_week))  # type: ignore[arg-type, operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight < time_to_minutes(rc.late_start_time)}) - (5 - rc.late_start_days_per_week)) * 10)  # type: ignore[arg-type, operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher late start limit")
    )

def teacher_early_end_limit(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.early_end_time is not None and rc.early_end_days_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight >= time_to_minutes(rc.early_end_time)}) > (5 - rc.early_end_days_per_week))  # type: ignore[arg-type, operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight >= time_to_minutes(rc.early_end_time)}) - (5 - rc.early_end_days_per_week)) * 10)  # type: ignore[arg-type, operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher early end limit")
    )

def teacher_max_presence_days(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.max_presence_days_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set}) > rc.max_presence_days_per_week)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set}) - rc.max_presence_days_per_week) * 10)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max presence days per week")
    )

def teacher_min_free_days(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.min_free_days_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set}) > (5 - rc.min_free_days_per_week))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set}) - (5 - rc.min_free_days_per_week)) * 10)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher min free days per week")
    )

def teacher_max_worked_am(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.max_worked_am_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight < ts.noon_boundary_minutes}) > rc.max_worked_am_per_week)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight < ts.noon_boundary_minutes}) - rc.max_worked_am_per_week) * 10)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max worked mornings per week")
    )

def teacher_max_worked_pm(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningTeacher)
        .join(PlanningCourse, Joiners.filtering(_course_has_teacher))
        .filter(lambda teacher, course: course.timeslot is not None)
        .group_by(
            lambda teacher, course: teacher.id,
            ConstraintCollectors.to_set(lambda teacher, course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher_id, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher_id, timeslots_set: teacher_id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher_id, timeslots_set, rc: rc.max_worked_pm_per_week is not None)
        .filter(lambda teacher_id, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight >= ts.noon_boundary_minutes}) > rc.max_worked_pm_per_week)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda teacher_id, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.minutes_from_midnight >= ts.noon_boundary_minutes}) - rc.max_worked_pm_per_week) * 10)  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Teacher max worked afternoons per week")
    )

def division_max_hours_per_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None)
        .group_by(
            lambda division, course: division.id,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda division_id, day, count: "Division", lambda rc: rc.resource_type),
            Joiners.equal(lambda division_id, day, count: division_id, lambda rc: rc.resource_id)
        )
        .filter(lambda division_id, day, count, rc: rc.max_hours_per_day is not None and count > rc.max_hours_per_day)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division_id, day, count, rc: int((count - rc.max_hours_per_day) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max hours per day")
    )

def division_max_hours_per_am(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None and _is_morning(course.timeslot))
        .group_by(
            lambda division, course: division.id,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda division_id, day, count: "Division", lambda rc: rc.resource_type),
            Joiners.equal(lambda division_id, day, count: division_id, lambda rc: rc.resource_id)
        )
        .filter(lambda division_id, day, count, rc: rc.max_hours_per_am is not None and count > rc.max_hours_per_am)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division_id, day, count, rc: int((count - rc.max_hours_per_am) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max hours per morning")
    )

def division_max_hours_per_pm(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None and (not _is_morning(course.timeslot)))
        .group_by(
            lambda division, course: division.id,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.count_bi()
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda division_id, day, count: "Division", lambda rc: rc.resource_type),
            Joiners.equal(lambda division_id, day, count: division_id, lambda rc: rc.resource_id)
        )
        .filter(lambda division_id, day, count, rc: rc.max_hours_per_pm is not None and count > rc.max_hours_per_pm)
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division_id, day, count, rc: int((count - rc.max_hours_per_pm) * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max hours per afternoon")
    )


def division_max_pedagogic_weight_per_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .filter(lambda division: division.max_pedagogic_weight_per_day is not None)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None)
        .group_by(
            lambda division, course: division,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.sum(lambda division, course: int(course.pedagogic_weight_total * 10))
        )
        .filter(lambda division, day, total_weight_int: total_weight_int > int(division.max_pedagogic_weight_per_day * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division, day, total_weight_int: total_weight_int - int(division.max_pedagogic_weight_per_day * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max pedagogic weight per day")
    )

def division_max_pedagogic_weight_per_am(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .filter(lambda division: division.max_pedagogic_weight_per_morning is not None)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None and _is_morning(course.timeslot))
        .group_by(
            lambda division, course: division,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.sum(lambda division, course: int(course.pedagogic_weight_total * 10))
        )
        .filter(lambda division, day, total_weight_int: total_weight_int > int(division.max_pedagogic_weight_per_morning * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division, day, total_weight_int: total_weight_int - int(division.max_pedagogic_weight_per_morning * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max pedagogic weight per morning")
    )

def division_max_pedagogic_weight_per_pm(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningDivision)
        .filter(lambda division: division.max_pedagogic_weight_per_afternoon is not None)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None and (not _is_morning(course.timeslot)))
        .group_by(
            lambda division, course: division,
            lambda division, course: course.timeslot.day_of_week,
            ConstraintCollectors.sum(lambda division, course: int(course.pedagogic_weight_total * 10))
        )
        .filter(lambda division, day, total_weight_int: total_weight_int > int(division.max_pedagogic_weight_per_afternoon * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .penalize(HardMediumSoftScore.of_hard(1000), lambda division, day, total_weight_int: total_weight_int - int(division.max_pedagogic_weight_per_afternoon * 10))  # type: ignore[operator]  # None écarté par un filtre précédent du flux
        .as_constraint("Division max pedagogic weight per afternoon")
    )


def _is_not_chronologically_before(c1: PlanningCourse, c2: PlanningCourse) -> bool:
    if c1.timeslot is None or c2.timeslot is None:
        return False
    if c1.timeslot.day_of_week > c2.timeslot.day_of_week:
        return True
    if c1.timeslot.day_of_week == c2.timeslot.day_of_week:
        return c1.timeslot.minutes_from_midnight >= c2.timeslot.minutes_from_midnight
    return False


def _are_consecutive(c1: PlanningCourse, c2: PlanningCourse) -> bool:
    if c1.timeslot is None or c2.timeslot is None:
        return False
    if c1.timeslot.day_of_week != c2.timeslot.day_of_week:
        return False
    if not weeks_overlap(c1.week_type, c2.week_type):  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        return False
    t1 = c1.timeslot.minutes_from_midnight
    t2 = c2.timeslot.minutes_from_midnight
    if t1 + c1.duration_minutes == t2:
        return True
    if t2 + c2.duration_minutes == t1:
        return True
    return False


def _share_reference_period(c1: PlanningCourse, c2: PlanningCourse, scope: str, custom_half_days: typing.Optional[int] = None) -> bool:
    if c1.timeslot is None or c2.timeslot is None:
        return False
    
    if scope == "QUINZAINE":
        # Même quinzaine / même alternance de semaine (A vs B)
        return c1.week_type == c2.week_type or c1.week_type == "W" or c2.week_type == "W"
        
    if not weeks_overlap(c1.week_type, c2.week_type):  # type: ignore[arg-type]  # variables de planification renseignées (for_each)
        return False
        
    if not periods_overlap(c1.period_mask, c2.period_mask):
        return False
        
    if scope == "SLOT":
        return c1.timeslot.id == c2.timeslot.id
    elif scope == "DAY":
        return c1.timeslot.day_of_week == c2.timeslot.day_of_week
    elif scope == "HALF_DAY":
        c1_am = _is_morning(c1.timeslot)
        c2_am = _is_morning(c2.timeslot)
        return c1.timeslot.day_of_week == c2.timeslot.day_of_week and c1_am == c2_am
    elif scope == "CUSTOM_HALF_DAYS":
        n = custom_half_days if custom_half_days is not None and custom_half_days > 0 else 1
        return (_half_day_index(c1.timeslot) // n) == (_half_day_index(c2.timeslot) // n)
    return False


def course_to_course_force_same_scope_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORCE_SAME_SCOPE" and not ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: not _share_reference_period(c1, c2, ctc.scope, ctc.custom_half_days))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course-to-course force same scope mandatory")
    )


def course_to_course_force_same_scope_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORCE_SAME_SCOPE" and ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: not _share_reference_period(c1, c2, ctc.scope, ctc.custom_half_days))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Course-to-course force same scope optional")
    )


def course_to_course_forbid_same_scope_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORBID_SAME_SCOPE" and not ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: _share_reference_period(c1, c2, ctc.scope, ctc.custom_half_days))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course-to-course forbid same scope mandatory")
    )


def course_to_course_forbid_same_scope_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORBID_SAME_SCOPE" and ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: _share_reference_period(c1, c2, ctc.scope, ctc.custom_half_days))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Course-to-course forbid same scope optional")
    )


def course_to_course_order_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "ORDER" and not ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: ctc.course_ids.index(c1.id) < ctc.course_ids.index(c2.id))
        .filter(lambda ctc, c1, c2: _is_not_chronologically_before(c1, c2))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course-to-course order mandatory")
    )


def course_to_course_order_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "ORDER" and ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: ctc.course_ids.index(c1.id) < ctc.course_ids.index(c2.id))
        .filter(lambda ctc, c1, c2: _is_not_chronologically_before(c1, c2))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Course-to-course order optional")
    )


def course_to_course_forbid_consecutive_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORBID_CONSECUTIVE" and not ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: _are_consecutive(c1, c2))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Course-to-course forbid consecutive mandatory")
    )


def course_to_course_forbid_consecutive_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourseToCourseConstraint)
        .filter(lambda ctc: ctc.type == "FORBID_CONSECUTIVE" and ctc.is_optional)
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c: c.id in ctc.course_ids and c.timeslot is not None)
        )
        .join(
            PlanningCourse,
            Joiners.filtering(lambda ctc, c1, c2: c2.id in ctc.course_ids and c1.id < c2.id and c2.timeslot is not None)
        )
        .filter(lambda ctc, c1, c2: _are_consecutive(c1, c2))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Course-to-course forbid consecutive optional")
    )




# ==========================================
# 9. SUBJECT SPECIFIC CONSTRAINTS
# ==========================================

def _course_in_subject_rule(rc, course) -> bool:
    """Le cours porte-t-il l'une des deux matières de la règle de matière `rc` (A = `resource_id`,
    B = `target_subject_b_id`) ? Toute paire ou tout triplet que comptent les règles `subject_*`
    est fait de tels cours : leurs filtres exigent toujours la matière A ou B de chaque cours."""
    return course.subject_id == rc.resource_id or course.subject_id == rc.target_subject_b_id


def _partner_subject(rc, first):
    """Matière que doit porter le second cours d'une paire, d'après le premier : B si le premier
    porte A, A sinon (A si A = B). Une paire que compte une règle `subject_*` est toujours faite d'un
    cours de A et d'un cours de B (de deux cours de A quand A = B) : indexer la jointure du second
    cours sur cette clé ne perd aucune paire, et évite de tester chaque cours contre toutes les
    paires (règle, premier cours). Miroir de `constraints.rs::partner_subject`."""
    if first.subject_id == rc.resource_id:
        return rc.target_subject_b_id
    return rc.resource_id


def _subject_rule_courses(constraint_factory: ConstraintFactory, rc_filter, course_filter):
    """Point de départ des règles de matière (famille `subject_*`) : paires `(rc, c1)` où `rc` est
    une règle de matière qui passe `rc_filter` et `c1` un cours de ses matières qui passe
    `course_filter`. Ces règles formaient d'abord toutes les paires (ou tous les triplets) de cours
    de même semaine ou de même matière, et ne cherchaient qu'ensuite une règle correspondante, même
    sans aucune règle saisie (architecture.md §26.K). Partir des lignes de règle, rares, ne coûte
    presque rien sans règle et se limite aux cours des matières visées sinon. Les filtres suivants
    sont ceux d'origine : les correspondances comptées sont les mêmes. La jointure du second cours
    vérifie en plus, comme le filtre final de chaque règle, que les deux cours partagent une classe
    visée par la règle (`_courses_match_rc_divisions`) : sans quoi des dizaines de milliers de paires
    entre classes différentes étaient formées pour rien (architecture.md § 26.L)."""
    return (
        constraint_factory.for_each(PlanningResourceConstraint)
        .filter(lambda rc: rc.resource_type == "Subject" and rc_filter(rc))
        .join(PlanningCourse,
              Joiners.filtering(lambda rc, c: _course_in_subject_rule(rc, c) and course_filter(c)))
    )


def subject_default_incompatible_same_day(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda c: c.timeslot is not None and c.subject_id is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda c: c.week_type),
              Joiners.equal(lambda c: c.subject_id))
        .filter(lambda c1, c2: c1.id < c2.id and c2.timeslot is not None)
        .filter(lambda c1, c2: _courses_share_division(c1, c2))
        .filter(lambda c1, c2: _share_reference_period(c1, c2, "DAY"))
        .if_not_exists(
            PlanningResourceConstraint,
            Joiners.equal(lambda c1, c2: "Subject", lambda rc: rc.resource_type),
            # Note d'architecture : Lors de la construction du PlanningProblem dans solver.py, 
            # l'attribut ORM 'target_subject_a_id' est dynamiquement mappé dans la propriété 'resource_id' 
            # de PlanningResourceConstraint pour unifier le modèle en RAM.
            Joiners.equal(lambda c1, c2: c1.subject_id, lambda rc: rc.resource_id),
            Joiners.equal(lambda c1, c2: c2.subject_id, lambda rc: rc.target_subject_b_id),
            Joiners.filtering(lambda c1, c2, rc: _courses_match_rc_divisions(c1, c2, rc))
        )
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Default Incompatible Same Day")
    )

def subject_incompatible_same_half_day_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_same_half_day is True and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _share_reference_period(c1, c2, "HALF_DAY"))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_same_half_day is True and not rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Incompatible Same Half Day Mandatory")
    )

def subject_incompatible_same_half_day_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_same_half_day is True and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _share_reference_period(c1, c2, "HALF_DAY"))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_same_half_day is True and rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Incompatible Same Half Day Optional")
    )

def subject_incompatible_same_day_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_same_day is True and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _share_reference_period(c1, c2, "DAY"))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_same_day is True and not rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Incompatible Same Day Mandatory")
    )

def subject_incompatible_same_day_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_same_day is True and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _share_reference_period(c1, c2, "DAY"))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_same_day is True and rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Incompatible Same Day Optional")
    )

def subject_incompatible_two_consecutive_days_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_two_consecutive_days is True and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: abs(c1.timeslot.day_of_week - c2.timeslot.day_of_week) <= 1)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_two_consecutive_days is True and not rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Incompatible Two Consecutive Days Mandatory")
    )

def subject_incompatible_two_consecutive_days_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.incompatible_two_consecutive_days is True and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: abs(c1.timeslot.day_of_week - c2.timeslot.day_of_week) <= 1)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.incompatible_two_consecutive_days is True and rc.is_optional)
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Incompatible Two Consecutive Days Optional")
    )

def _subject_minutes_excess(rows: list, max_hours: float, per_half_day: bool) -> int:
    """Dépassement, en minutes, du volume horaire autorisé pour les matières de la contrainte,
    par jour (ou par demi-journée si `per_half_day`), pour une classe. Pire des deux semaines
    réelles."""
    limit = int(round(max_hours * 60))
    worst = 0
    for week in ("A", "B"):
        totals: dict[tuple[int, bool], int] = {}
        for day, start, duration, _week_type, noon in _rows_for_week(rows, week):
            key = (day, start < noon) if per_half_day else (day, True)
            totals[key] = totals.get(key, 0) + duration
        excess = 0
        for total in totals.values():
            if total > limit:
                excess += total - limit
        worst = max(worst, excess)
    return worst


def _subject_rc_applies(division, course, rc) -> bool:
    """Contrainte de matière (`resource_type == "Subject"`) qui vise la matière de ce cours (A ou
    B) et dont le périmètre de classes (vide = toutes) inclut cette classe."""
    if rc.resource_type != "Subject":
        return False
    if course.subject_id != rc.resource_id and course.subject_id != rc.target_subject_b_id:
        return False
    return len(rc.division_ids) == 0 or division.id in rc.division_ids


def _rc_has_max_hours_per_day(rc) -> bool:
    return rc.max_hours_per_day is not None


def _rc_has_max_hours_per_half_day(rc) -> bool:
    return rc.max_hours_per_half_day is not None


def _subject_max_hours(constraint_factory, has_limit, limit_of, per_half_day: bool, optional: bool, name: str):
    score = HardMediumSoftScore.ONE_MEDIUM if optional else HardMediumSoftScore.of_hard(1000)
    return (
        constraint_factory.for_each(PlanningDivision)
        .join(PlanningCourse, Joiners.filtering(_course_has_division))
        .filter(lambda division, course: course.timeslot is not None and course.subject_id is not None)
        .join(PlanningResourceConstraint,
              Joiners.filtering(lambda division, course, rc: _subject_rc_applies(division, course, rc)
                                and has_limit(rc) and rc.is_optional == optional))
        .group_by(
            lambda division, course, rc: division.id,
            lambda division, course, rc: rc.id,
            ConstraintCollectors.to_list(lambda division, course, rc:
                (course.timeslot.day_of_week, course.timeslot.minutes_from_midnight, course.duration_minutes,
                 course.week_type, course.timeslot.noon_boundary_minutes))
        )
        .join(PlanningResourceConstraint, Joiners.equal(lambda division_id, rc_id, rows: rc_id, lambda rc: rc.id))
        .filter(lambda division_id, rc_id, rows, rc: _subject_minutes_excess(rows, limit_of(rc), per_half_day) > 0)
        .penalize(score, lambda division_id, rc_id, rows, rc: _subject_minutes_excess(rows, limit_of(rc), per_half_day))
        .as_constraint(name)
    )


def subject_max_hours_per_day_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return _subject_max_hours(constraint_factory, _rc_has_max_hours_per_day, lambda rc: rc.max_hours_per_day,
                              False, False, "Subject Max Hours Per Day Mandatory")

def subject_max_hours_per_day_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return _subject_max_hours(constraint_factory, _rc_has_max_hours_per_day, lambda rc: rc.max_hours_per_day,
                              False, True, "Subject Max Hours Per Day Optional")

def subject_max_hours_per_half_day_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return _subject_max_hours(constraint_factory, _rc_has_max_hours_per_half_day, lambda rc: rc.max_hours_per_half_day,
                              True, False, "Subject Max Hours Per Half Day Mandatory")

def subject_max_hours_per_half_day_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return _subject_max_hours(constraint_factory, _rc_has_max_hours_per_half_day, lambda rc: rc.max_hours_per_half_day,
                              True, True, "Subject Max Hours Per Half Day Optional")


def subject_min_free_half_days_between_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    """Au moins `min_free_half_days_between` demi-journées libres entre un cours de A et un cours
    de B de la même classe : violée dès que l'écart d'index de demi-journée est ≤ ce minimum (des
    index 0 et 3 laissent 2 demi-journées libres entre les deux)."""
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.min_free_half_days_between is not None and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.min_free_half_days_between is not None and not rc.is_optional)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .filter(lambda rc, c1, c2: abs(_half_day_index(c1.timeslot) - _half_day_index(c2.timeslot)) <= rc.min_free_half_days_between)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Min Free Half Days Between Mandatory")
    )

def subject_min_free_half_days_between_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.min_free_half_days_between is not None and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.min_free_half_days_between is not None and rc.is_optional)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: (c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or (c2.subject_id == rc.resource_id and c1.subject_id == rc.target_subject_b_id))
        .filter(lambda rc, c1, c2: abs(_half_day_index(c1.timeslot) - _half_day_index(c2.timeslot)) <= rc.min_free_half_days_between)
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Min Free Half Days Between Optional")
    )

def subject_prevent_consecutive_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: (rc.prevent_consecutive_a_then_b is True or rc.prevent_consecutive_b_then_a is True) and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id != c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _are_consecutive(c1, c2))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: not rc.is_optional and (
            (rc.prevent_consecutive_a_then_b is True and c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or
            (rc.prevent_consecutive_b_then_a is True and c1.subject_id == rc.target_subject_b_id and c2.subject_id == rc.resource_id)
        ))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Prevent Consecutive A then B or B then A Mandatory")
    )

def subject_prevent_consecutive_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: (rc.prevent_consecutive_a_then_b is True or rc.prevent_consecutive_b_then_a is True) and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id != c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: _are_consecutive(c1, c2))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.is_optional and (
            (rc.prevent_consecutive_a_then_b is True and c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or
            (rc.prevent_consecutive_b_then_a is True and c1.subject_id == rc.target_subject_b_id and c2.subject_id == rc.resource_id)
        ))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Prevent Consecutive A then B or B then A Optional")
    )

def subject_weekly_order_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.weekly_order in ("B_BEFORE_A", "A_BEFORE_B") and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id != c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: not _is_not_chronologically_before(c1, c2))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: not rc.is_optional and (
            (rc.weekly_order == "B_BEFORE_A" and c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or
            (rc.weekly_order == "A_BEFORE_B" and c1.subject_id == rc.target_subject_b_id and c2.subject_id == rc.resource_id)
        ))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Weekly Order Mandatory")
    )

def subject_weekly_order_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.weekly_order in ("B_BEFORE_A", "A_BEFORE_B") and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id != c2.id and c2.timeslot is not None)
        
        .filter(lambda rc, c1, c2: not _is_not_chronologically_before(c1, c2))
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.is_optional and (
            (rc.weekly_order == "B_BEFORE_A" and c1.subject_id == rc.resource_id and c2.subject_id == rc.target_subject_b_id) or
            (rc.weekly_order == "A_BEFORE_B" and c1.subject_id == rc.target_subject_b_id and c2.subject_id == rc.resource_id)
        ))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Weekly Order Optional")
    )

def subject_max_separation_successive_days_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.max_separation == "SUCCESSIVE_DAYS" and not rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.max_separation == "SUCCESSIVE_DAYS" and not rc.is_optional)
        .filter(lambda rc, c1, c2: abs(c1.timeslot.day_of_week - c2.timeslot.day_of_week) > 1)
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Max Separation Successive Days Mandatory")
    )

def subject_max_separation_successive_days_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.max_separation == "SUCCESSIVE_DAYS" and rc.is_optional, lambda c: c.timeslot is not None)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.max_separation == "SUCCESSIVE_DAYS" and rc.is_optional)
        .filter(lambda rc, c1, c2: abs(c1.timeslot.day_of_week - c2.timeslot.day_of_week) > 1)
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Max Separation Successive Days Optional")
    )

def subject_group_course_order_group_before_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE" and not rc.is_optional, lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c2.is_full_class and not c1.is_full_class and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.group_course_order == "GROUP_BEFORE" and not rc.is_optional)
        .filter(lambda rc, c1, c2: _is_not_chronologically_before(c1, c2))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Group Course Order Group Before Mandatory")
    )

def subject_group_course_order_group_before_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE" and rc.is_optional, lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c2.is_full_class and not c1.is_full_class and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.group_course_order == "GROUP_BEFORE" and rc.is_optional)
        .filter(lambda rc, c1, c2: _is_not_chronologically_before(c1, c2))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Group Course Order Group Before Optional")
    )

def subject_group_course_order_group_after_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_AFTER" and not rc.is_optional, lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c2.is_full_class and not c1.is_full_class and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.group_course_order == "GROUP_AFTER" and not rc.is_optional)
        .filter(lambda rc, c1, c2: _is_not_chronologically_before(c2, c1))
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Group Course Order Group After Mandatory")
    )

def subject_group_course_order_group_after_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(constraint_factory, lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_AFTER" and rc.is_optional, lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.week_type, lambda c2: c2.week_type),
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id),
              Joiners.equal(lambda rc, c1: _partner_subject(rc, c1), lambda c2: c2.subject_id),
              Joiners.filtering(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc)))
        .filter(lambda rc, c1, c2: c2.is_full_class and not c1.is_full_class and c2.timeslot is not None)
        .filter(lambda rc, c1, c2: rc.resource_id == rc.target_subject_b_id)
        .filter(lambda rc, c1, c2: _courses_match_rc_divisions(c1, c2, rc))
        .filter(lambda rc, c1, c2: rc.group_course_order == "GROUP_AFTER" and rc.is_optional)
        .filter(lambda rc, c1, c2: _is_not_chronologically_before(c2, c1))
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Group Course Order Group After Optional")
    )

def subject_group_course_order_group_before_or_after_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(
            constraint_factory,
            lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE_OR_AFTER" and not rc.is_optional,
            lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .filter(lambda rc, c1: c1.subject_id == rc.resource_id)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None and len(c2.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1, c2: c1.subject_id, lambda c3: c3.subject_id),
              Joiners.filtering(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc)))
        .filter(lambda rc, c1, c2, c3: c3.timeslot is not None and c3.is_full_class and not c1.is_full_class and not c2.is_full_class)
        .filter(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc))
        .filter(lambda rc, c1, c2, c3:
            (not _is_not_chronologically_before(c1, c3) and not _is_not_chronologically_before(c3, c2)) or
            (not _is_not_chronologically_before(c2, c3) and not _is_not_chronologically_before(c3, c1))
        )
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Group Course Order Group Before Or After Mandatory")
    )

def subject_group_course_order_group_before_or_after_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(
            constraint_factory,
            lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE_OR_AFTER" and rc.is_optional,
            lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .filter(lambda rc, c1: c1.subject_id == rc.resource_id)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None and len(c2.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1, c2: c1.subject_id, lambda c3: c3.subject_id),
              Joiners.filtering(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc)))
        .filter(lambda rc, c1, c2, c3: c3.timeslot is not None and c3.is_full_class and not c1.is_full_class and not c2.is_full_class)
        .filter(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc))
        .filter(lambda rc, c1, c2, c3:
            (not _is_not_chronologically_before(c1, c3) and not _is_not_chronologically_before(c3, c2)) or
            (not _is_not_chronologically_before(c2, c3) and not _is_not_chronologically_before(c3, c1))
        )
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Group Course Order Group Before Or After Optional")
    )

def subject_group_course_order_group_before_or_after_fortnight_mandatory(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(
            constraint_factory,
            lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE_OR_AFTER_FORTNIGHT" and not rc.is_optional,
            lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .filter(lambda rc, c1: c1.subject_id == rc.resource_id)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None and len(c2.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1, c2: c1.subject_id, lambda c3: c3.subject_id),
              Joiners.filtering(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc)))
        .filter(lambda rc, c1, c2, c3: c3.timeslot is not None and c3.is_full_class and not c1.is_full_class and not c2.is_full_class)
        .filter(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc))
        .filter(lambda rc, c1, c2, c3:
            (not _is_not_chronologically_before(c1, c3) and not _is_not_chronologically_before(c2, c3)) or
            (not _is_not_chronologically_before(c3, c1) and not _is_not_chronologically_before(c3, c2))
        )
        .penalize(HardMediumSoftScore.of_hard(1000))
        .as_constraint("Subject Group Course Order Group Before Or After Fortnight Mandatory")
    )

def subject_group_course_order_group_before_or_after_fortnight_optional(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        _subject_rule_courses(
            constraint_factory,
            lambda rc: rc.resource_id == rc.target_subject_b_id and rc.group_course_order == "GROUP_BEFORE_OR_AFTER_FORTNIGHT" and rc.is_optional,
            lambda c: c.timeslot is not None and len(c.class_part_ids) > 0)
        .filter(lambda rc, c1: c1.subject_id == rc.resource_id)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1: c1.subject_id, lambda c2: c2.subject_id))
        .filter(lambda rc, c1, c2: c1.id < c2.id and c2.timeslot is not None and len(c2.class_part_ids) > 0)
        .join(PlanningCourse,
              Joiners.equal(lambda rc, c1, c2: c1.subject_id, lambda c3: c3.subject_id),
              Joiners.filtering(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc)))
        .filter(lambda rc, c1, c2, c3: c3.timeslot is not None and c3.is_full_class and not c1.is_full_class and not c2.is_full_class)
        .filter(lambda rc, c1, c2, c3: _courses_match_rc_divisions(c1, c3, rc) and _courses_match_rc_divisions(c2, c3, rc))
        .filter(lambda rc, c1, c2, c3:
            (not _is_not_chronologically_before(c1, c3) and not _is_not_chronologically_before(c2, c3)) or
            (not _is_not_chronologically_before(c3, c1) and not _is_not_chronologically_before(c3, c2))
        )
        .penalize(HardMediumSoftScore.ONE_MEDIUM)
        .as_constraint("Subject Group Course Order Group Before Or After Fortnight Optional")
    )




