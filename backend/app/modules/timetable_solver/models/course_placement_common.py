"""
Collecte de données neutre pour le domaine COURSE_PLACEMENT (plan_migration_multi_solver.md §2.1) —
toute la lecture SQLAlchemy et TOUTES les règles métier (multi-établissement, sentinelles,
résolution de week_type...) vivent ICI, dans des dataclasses neutres, zéro import Timefold/JPype.
`timefold_engine/course_placement_adapter.py` convertit ces DTOs vers les types Timefold par un
mapping champ à champ strictement mécanique, sans aucune règle métier ; un futur
`solverforge_engine/course_placement_adapter.py` fera de même vers son propre format (JSON/PyO3) —
les deux adaptateurs appellent `gather_course_placement_data` sans jamais dupliquer cette collecte.
"""
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPartLink, Group, Partition
from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
from backend.app.modules.base_school.models.period import Period
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import (
    CourseToCourseConstraint,
    ResourceConstraint,
    SubjectToSubjectConstraint,
)
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.preference import ResourcePreference
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.models.half_board_collection import (
    HalfBoardProfileData,
    HalfBoardServiceData,
    gather_half_board_data,
)
from backend.app.modules.timetable_solver.models.occupancy_collection import (
    AudienceSegmentData,
    TeacherSegmentData,
    gather_occupancy_data,
)
from backend.app.modules.timetable_solver.models.period_masks import build_period_masks, combined_period_mask
from backend.app.modules.timetable_solver.models.sites_collection import (
    SiteMaxChangesData,
    SiteSegmentData,
    SiteTravelData,
    SiteUnitData,
    gather_sites_data,
)


@dataclass
class TeacherData:
    id: int
    name: str


@dataclass
class NonTeachingStaffData:
    id: int
    first_name: str
    last_name: str


@dataclass
class DivisionData:
    id: int
    name: str
    max_pedagogic_weight_per_day: Optional[float] = None
    max_pedagogic_weight_per_morning: Optional[float] = None
    max_pedagogic_weight_per_afternoon: Optional[float] = None


@dataclass
class TimeslotData:
    id: int
    day_of_week: int
    minutes_from_midnight: int
    absolute_end_of_day: int
    noon_boundary_minutes: int
    morning_break_minutes: Optional[int] = None
    afternoon_break_minutes: Optional[int] = None


@dataclass
class ClassPartLinkData:
    class_part_a_id: int
    class_part_b_id: int


@dataclass
class PreferenceData:
    id: int
    resource_type: str
    resource_id: int
    timeslot_id: int
    preference_level: str
    week_type: str = "W"
    period_ids: List[int] = field(default_factory=list)
    period_mask: int = 0


@dataclass
class CourseToCourseConstraintData:
    id: int
    type: str
    scope: str = "SLOT"
    custom_half_days: Optional[int] = None
    course_ids: List[int] = field(default_factory=list)
    is_optional: bool = True
    label: Optional[str] = None


@dataclass
class ResourceConstraintData:
    id: int
    resource_type: str
    resource_id: Optional[int]
    is_optional: bool = True
    target_subject_a_id: Optional[int] = None
    target_subject_b_id: Optional[int] = None
    incompatible_same_half_day: bool = False
    incompatible_same_day: bool = False
    incompatible_two_consecutive_days: bool = False
    min_free_half_days_between: Optional[int] = None
    prevent_consecutive_a_then_b: bool = False
    prevent_consecutive_b_then_a: bool = False
    max_hours_per_day: Optional[float] = None
    max_hours_per_half_day: Optional[float] = None
    weekly_order: str = "NONE"
    group_course_order: str = "NONE"
    max_separation: str = "NONE"
    division_ids: List[int] = field(default_factory=list)
    max_hours_per_am: Optional[float] = None
    max_hours_per_pm: Optional[float] = None
    max_presence_days_per_week: Optional[int] = None
    max_presence_hours_per_day: Optional[float] = None
    late_start_days_per_week: Optional[int] = None
    late_start_time: Optional[str] = None
    early_end_days_per_week: Optional[int] = None
    early_end_time: Optional[str] = None
    min_free_days_per_week: Optional[int] = None
    min_free_half_days_per_week: Optional[int] = None
    max_worked_am_per_week: Optional[int] = None
    max_worked_pm_per_week: Optional[int] = None
    only_one_half_day_per_day: bool = False
    max_gap_hours_per_week: int = 2
    # Nombre de jours de la grille (jours distincts parmi les créneaux actifs), recopié sur CHAQUE
    # contrainte à la collecte : c'est la taille de la semaine contre laquelle se compte
    # `min_free_half_days_per_week` (2 demi-journées par jour de grille). Porté ici plutôt que
    # supposé à 5, pour une grille qui inclut le samedi.
    grid_day_count: int = 5


@dataclass
class GroupDemandData:
    course_id: int
    demand_key: str
    group_id: int
    needed_count: int
    group_leaf_ids: List[int] = field(default_factory=list)


# Bornes ouvertes d'une ligne d'élève détaché (pas de date de début ou de fin), en jours ordinaux
# (date.toordinal()) : les deux moteurs comparent des entiers, jamais des dates.
DETACHED_OPEN_BEGIN = 0
DETACHED_OPEN_END = 99_999_999


@dataclass
class DetachedStudentData:
    """
    Un élève détaché dans un cours (spec.md, « Élèves détachés et aménagements d'emploi du
    temps »), avec la période de sa ligne : deux cours où le même élève est détaché ne se
    chevauchent pas, PENDANT les jours où ses deux lignes sont actives (règle stricte « Conflit
    d'élève détaché »). Les jours sont des ordinaux (DETACHED_OPEN_* pour une borne ouverte).
    """
    student_id: int
    begin_day: int = DETACHED_OPEN_BEGIN
    end_day: int = DETACHED_OPEN_END


def detached_students_overlap(entries_a: List[DetachedStudentData], entries_b: List[DetachedStudentData]) -> bool:
    """Même élève, et périodes des deux lignes qui ont au moins un jour commun."""
    for a in entries_a:
        for b in entries_b:
            if a.student_id == b.student_id and a.begin_day <= b.end_day and b.begin_day <= a.end_day:
                return True
    return False


def top_level_course_resolver(db: Session):
    """Fonction qui ramène un id de cours à celui de son cours de PREMIER NIVEAU (le seul que le
    solveur place) : un cours enfant d'un cours composé suit toujours son parent."""
    parent_of = dict(db.execute(select(Course.id, Course.parent_id)).tuples().all())

    def top_level(course_id: int) -> int:
        seen = set()
        while (parent_id := parent_of.get(course_id)) is not None and course_id not in seen:
            seen.add(course_id)
            course_id = parent_id
        return course_id

    return top_level


@dataclass(frozen=True)
class PlacementScope:
    """
    Périmètre d'un placement automatique : les cours que le calcul a le droit de déplacer.
    Tous les autres sont gelés — épinglés dans le problème, jamais réécrits par `write_back` — et,
    s'ils ne sont pas placés, laissés hors du problème (voir `gather_course_placement_data`).

    - `school_id` : seuls les cours de cet établissement (US2, multi-établissement).
    - `course_ids` : seuls ces cours de PREMIER NIVEAU (placement d'une sélection, spec.md, US
      « Placer une sélection de cours ») ; `None` = pas de restriction. Construit par `build`, qui
      ramène un cours enfant à son parent.

    Un cours épinglé (`is_pinned`) reste épinglé même s'il est dans le périmètre : le périmètre ne
    fait que retirer des libertés, jamais en ajouter.

    `soft_freeze` (gel souple, sélection seulement) : un cours placé de l'établissement hors de la
    sélection n'est plus épinglé mais « gelé souple » (`is_soft_frozen`) — le moteur peut le
    déplacer, chaque déplacement lui coûtant très cher au niveau des objectifs (contrainte
    « Frozen course moved », poids `SOFT_FREEZE_MOVE_PENALTY`) : il ne le fera que pour placer un
    cours de plus (niveau dur), jamais pour améliorer un objectif. Il ne peut jamais finir non
    placé (« Frozen course unplaced », niveau dur, `SOFT_FREEZE_UNPLACED_PENALTY`).

    Point de départ des cours gelés souples, différent selon le moteur (constaté par essais,
    test_placement_scope.py) :
    - SolverForge : ils partent À LEUR PLACE (cette collecte), et sa recherche locale sait faire
      de la place (déplacer un cours gelé, puis placer le cours sélectionné). Partis non placés
      au contraire, sa construction « first fit » prenait le tout premier créneau venu (n'importe
      lequel vaut mieux que la pénalité d'un cours gelé non placé), conflits compris, et la
      recherche locale ne s'en remettait pas ;
    - Timefold : ils partent NON PLACÉS (son adaptateur, créneau d'origine retenu dans
      `original_timeslot_id`), la sélection en tête de liste. Laissés à leur place, ils ne
      bougeaient jamais : faire de la place commence par un pas qui dégrade le score, que sa
      recherche locale refuse. Reconstruits après la sélection par sa construction (qui choisit
      le MEILLEUR créneau de chaque cours), chacun retrouve sa place si elle est libre.
    Dans les deux cas, pas d'arrêt à la première solution faisable en gel souple : elle peut porter
    un déplacement inutile, que seule la recherche locale corrige (arrêt « sans amélioration »).

    Le gel souple ne sert qu'en DEUXIÈME passe : le placement d'une sélection en gel souple lance
    d'abord une passe stricte (cours gelés épinglés), puis la passe souple seulement si des cours
    sélectionnés restent non placés (`selection_has_unplaced`). Sur SolverForge, une passe souple
    seule échouait souvent là où la passe stricte réussit (deux cours en quinzaine à caser sur le
    même créneau : 5 échecs sur 6 en souple, 0 sur 6 en strict, test_placement_scope.py) ; et quand
    la passe stricte place tout, la garantie est entière : aucun cours non sélectionné n'a bougé.
    """
    school_id: Optional[int] = None
    course_ids: Optional[frozenset] = None
    soft_freeze: bool = False

    @classmethod
    def build(cls, db: Session, school_id: Optional[int] = None, course_ids: Optional[Iterable[int]] = None,
              soft_freeze: bool = False) -> "PlacementScope":
        if course_ids is None:
            return cls(school_id=school_id)
        top_level = top_level_course_resolver(db)
        return cls(school_id=school_id, course_ids=frozenset(top_level(int(course_id)) for course_id in course_ids),
                   soft_freeze=bool(soft_freeze))

    def in_school(self, course) -> bool:
        return self.school_id is None or course.school_id == self.school_id

    def is_movable(self, course) -> bool:
        """Cours que le calcul déplace librement : dans l'établissement et dans la sélection."""
        if not self.in_school(course):
            return False
        if self.course_ids is not None and course.id not in self.course_ids:
            return False
        return True

    def is_soft_frozen(self, course) -> bool:
        """Cours hors sélection que le gel souple laisse déplacer, à un coût dissuasif."""
        return self.soft_freeze and self.in_school(course) and not self.is_movable(course)

    def is_writable(self, course) -> bool:
        """Cours dont `write_back` peut écrire le résultat : déplaçable, ou gelé souple déjà placé
        (le seul cas où il est dans le problème)."""
        return self.is_movable(course) or (self.is_soft_frozen(course) and course.timeslot_id is not None)


# Coût d'un déplacement de cours gelé souple, au niveau des objectifs (M). Bien au-delà de ce
# qu'un seul déplacement peut faire gagner sur les objectifs (trous en minutes, préférences
# pondérées 10, excès ×10…), donc jamais rentable pour eux ; toujours sous le niveau dur, donc
# toujours accepté pour placer un cours de plus. Pas plus haut : le score moyen de Timefold est un
# entier 32 bits, et la somme des pénalités doit y tenir.
SOFT_FREEZE_MOVE_PENALTY = 100_000
# Coût, au niveau dur, d'un cours gelé souple laissé non placé : bien au-delà d'une infraction à une
# règle stricte (1 000) — un cours gelé, même en conflit à sa place d'origine, y reste plutôt que de
# sortir de l'emploi du temps. Le placement d'une sélection ne retire jamais un cours non choisi.
SOFT_FREEZE_UNPLACED_PENALTY = 1_000_000


def movable_selected_course_ids(db: Session, course_ids: Iterable[int]) -> List[int]:
    """
    Cours de la sélection que le calcul pourra déplacer : ramenés à leur cours de premier niveau
    (un cours enfant suit son parent), sans les cours épinglés. Refuse une sélection où il n'y a
    rien à déplacer — le calcul tournerait pour rien. Appelée à l'entrée des deux chemins du
    placement d'une sélection : l'assistant (calcul sur le serveur) et `GET .../problem` (calcul
    dans le navigateur).
    """
    from backend.app.core.i18n import _
    scope = PlacementScope.build(db, course_ids=course_ids)
    movable = db.execute(
        select(Course.id).filter(Course.id.in_(scope.course_ids or []), Course.parent_id.is_(None), Course.is_pinned.is_(False))
    ).scalars().all()
    if not movable:
        raise ValueError(_("Aucun cours à déplacer dans la sélection : les cours sélectionnés sont tous épinglés."))
    return sorted(movable)


# Ordre de construction (lot 3, roadmap.md) : les cours les plus contraints d'abord. Interrupteur
# lu par gather_course_placement_data, coupé par le banc de mesure (backend/tools/
# bench_construction_order.py) pour comparer avec et sans tri.
ORDER_COURSES_BY_DIFFICULTY = True


def _unsuited_minutes_by_resource(preferences, timeslots) -> dict:
    """{(type de ressource, id): {jour: [minutes de début des créneaux « Indisponible »]}} — seules
    les préférences de niveau « Unsuited » (indisponibilité stricte) comptent."""
    slot_by_id = {t.id: t for t in timeslots}
    unsuited: dict = {}
    for pref in preferences:
        if pref.preference_level != "Unsuited" or pref.timeslot_id not in slot_by_id:
            continue
        slot = slot_by_id[pref.timeslot_id]
        unsuited.setdefault((pref.resource_type, pref.resource_id), {}).setdefault(slot.day_of_week, []).append(slot.minutes_from_midnight)
    return unsuited


def construction_order_key(course: "CourseData", unsuited: dict, timeslots) -> tuple:
    """Clé de tri « le plus contraint d'abord » d'un cours, croissante :
    1. le nombre de créneaux de début encore possibles — le cours tient dans la journée, et aucune
       de ses ressources (enseignants, personnels, classes, le cours lui-même) n'est indisponible
       pendant sa durée (le moins de choix d'abord : c'est le critère qui compte le plus) ;
    2. la durée, la plus longue d'abord ;
    3. le nombre de ressources engagées, le plus grand d'abord.
    Estimation volontairement simple (semaines A/B et périodes ignorées) : elle ne sert qu'à
    ordonner, jamais à décider d'un placement."""
    resources = (
        [("Teacher", r) for r in course.teacher_ids]
        + [("NonTeachingStaff", r) for r in course.non_teaching_staff_ids]
        + [("Division", r) for r in (course.all_division_ids or course.division_ids)]
        + [("Course", course.id)]
    )
    blocked_by_day: dict = {}
    for resource in resources:
        for day, minutes in unsuited.get(resource, {}).items():
            blocked_by_day.setdefault(day, []).extend(minutes)
    duration = course.duration_minutes or 0
    possible = 0
    for slot in timeslots:
        start, end = slot.minutes_from_midnight, slot.minutes_from_midnight + duration
        if end > slot.absolute_end_of_day:
            continue
        if any(start <= minute < end for minute in blocked_by_day.get(slot.day_of_week, ())):
            continue
        possible += 1
    resource_count = (len(course.teacher_ids) + len(course.non_teaching_staff_ids)
                      + len(course.all_division_ids or course.division_ids) + len(course.class_part_ids)
                      + len(course.leaf_classroom_ids))
    return (possible, -duration, -resource_count)


def order_courses_for_construction(courses: List["CourseData"], preferences, timeslots) -> List["CourseData"]:
    """Cours triés pour l'heuristique de construction — « first fit » de SolverForge et de Timefold
    parcourt les cours dans l'ordre de la liste : les plus contraints d'abord
    (construction_order_key), comme le conseil d'EDT de placer d'abord les cours difficiles, mais
    sans rien demander à l'utilisateur. En gel souple, la sélection reste en tête (cours non
    `move_penalized` d'abord, voir PlacementScope). Tri stable ; sans effet sur les cours déjà
    placés, que la construction ne touche pas."""
    unsuited = _unsuited_minutes_by_resource(preferences, timeslots)
    return sorted(courses, key=lambda c: (c.move_penalized, construction_order_key(c, unsuited, timeslots)))


def selection_has_unplaced(db: Session, course_ids: Iterable[int]) -> bool:
    """Reste-t-il un cours déplaçable de la sélection sans créneau ? Condition de la passe souple
    du placement d'une sélection (course_placement_solver.py::build_course_placement_phases)."""
    scope = PlacementScope.build(db, course_ids=course_ids)
    return db.execute(
        select(Course.id).filter(
            Course.id.in_(scope.course_ids or []), Course.parent_id.is_(None),
            Course.is_pinned.is_(False), Course.timeslot_id.is_(None),
        ).limit(1)
    ).first() is not None


def gather_detached_students(db: Session) -> dict:
    """
    Élèves détachés de chaque cours de PREMIER NIVEAU (le seul que le solveur place) : ceux du cours
    lui-même et ceux de ses cours enfants, comme la cascade des autres ressources vers le parent
    (Course._cascade_resources_to_parent). Une ligne vise toujours un cours réel (simple ou enfant).
    """
    from backend.app.modules.timetable_base.models.student_course_adjustment import (
        StudentCourseAdjustment,
        StudentCourseAdjustmentMode,
    )

    top_level = top_level_course_resolver(db)

    by_course: dict = {}
    lines = db.execute(select(StudentCourseAdjustment).filter(StudentCourseAdjustment.mode == StudentCourseAdjustmentMode.DETACHED)).scalars().all()
    for line in lines:
        begin, end = line.effective_begin_date, line.effective_end_date
        by_course.setdefault(top_level(line.course_id), []).append(DetachedStudentData(
            student_id=line.student_id,
            begin_day=begin.toordinal() if begin else DETACHED_OPEN_BEGIN,
            end_day=end.toordinal() if end else DETACHED_OPEN_END,
        ))
    return by_course


@dataclass
class CourseData:
    id: int
    duration_minutes: int
    subject_id: Optional[int] = None
    teacher_ids: List[int] = field(default_factory=list)
    non_teaching_staff_ids: List[int] = field(default_factory=list)
    division_ids: List[int] = field(default_factory=list)
    timeslot_id: Optional[int] = None
    is_pinned: bool = False
    forbid_break_overlap: bool = False
    original_timeslot_id: Optional[int] = None
    parent_id: Optional[int] = None
    pedagogic_weight_total: float = 0.0
    leaf_classroom_ids: List[int] = field(default_factory=list)
    week_type_range: List[str] = field(default_factory=lambda: ["W"])
    week_type: Optional[str] = None
    class_part_ids: List[int] = field(default_factory=list)
    period_ids: List[int] = field(default_factory=list)
    period_mask: int = 0
    all_division_ids: List[int] = field(default_factory=list)
    is_full_class: bool = False
    detached_students: List[DetachedStudentData] = field(default_factory=list)
    # Demi-pension (BR-006) : profils d'élèves que ce cours concerne (voir half_board_collection.py).
    half_board_profile_ids: List[int] = field(default_factory=list)
    # Sites distants (BR-007) : présences des ressources du cours sur un site, relatives à son
    # début (voir sites_collection.py) ; vide tant qu'aucune donnée de site ne déclenche la règle.
    site_segments: List[SiteSegmentData] = field(default_factory=list)
    # Calcul par séance, étape 1 (lot 3 bis) : plages réelles des enseignants et du public d'un cours
    # composé dont les séances n'occupent pas tout le bloc (voir occupancy_collection.py) — lues par
    # les règles de trous et les statistiques seulement ; vides pour tout autre cours.
    teacher_segments: List[TeacherSegmentData] = field(default_factory=list)
    audience_segments: List[AudienceSegmentData] = field(default_factory=list)
    # Gel souple (PlacementScope.soft_freeze) : quitter son créneau ou sa semaine d'origine coûte
    # SOFT_FREEZE_MOVE_PENALTY (contrainte « Frozen course moved »).
    move_penalized: bool = False


@dataclass
class CoursePlacementProblemData:
    teachers: List[TeacherData]
    non_teaching_staffs: List[NonTeachingStaffData]
    divisions: List[DivisionData]
    timeslots: List[TimeslotData]
    courses: List[CourseData]
    class_part_links: List[ClassPartLinkData] = field(default_factory=list)
    preferences: List[PreferenceData] = field(default_factory=list)
    group_demands: List[GroupDemandData] = field(default_factory=list)
    resource_constraints: List[ResourceConstraintData] = field(default_factory=list)
    course_to_course_constraints: List[CourseToCourseConstraintData] = field(default_factory=list)
    # Demi-pension (BR-006) : vides sans service paramétré, et les deux règles sont alors sans effet.
    half_board_services: List[HalfBoardServiceData] = field(default_factory=list)
    half_board_profiles: List[HalfBoardProfileData] = field(default_factory=list)
    half_board_exempt_teacher_ids: List[int] = field(default_factory=list)
    half_board_exempt_division_ids: List[int] = field(default_factory=list)
    half_board_step_minutes: int = 30
    # Paramètre HALF_BOARD_BALANCE : équilibrage des services (préférence souple).
    half_board_balance: bool = False
    # Sites distants (BR-007) : `sites_active` faux tant qu'aucun temps de trajet, changement « aux
    # pauses » ni maximum de changements n'est saisi — les règles sont alors sans effet. Les classes
    # sont évaluées par unités (classe entière ou profil d'élèves, voir sites_collection.py).
    sites_active: bool = False
    site_travels: List[SiteTravelData] = field(default_factory=list)
    site_units: List[SiteUnitData] = field(default_factory=list)
    site_teacher_max_changes: List[SiteMaxChangesData] = field(default_factory=list)
    site_pause_minutes: List[int] = field(default_factory=list)
    site_step_minutes: int = 30
    site_unknown_course_ids: List[int] = field(default_factory=list)


def _course_relations() -> list:
    """Relations d'un cours que lit la collecte (ici, et dans half_board_collection.py et
    sites_collection.py)."""
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement

    return [
        selectinload(Course.teachers),
        selectinload(Course.non_teaching_staffs),
        selectinload(Course.divisions).selectinload(Division.partitions).selectinload(Partition.class_parts),
        selectinload(Course.groups).selectinload(Group.class_parts),
        selectinload(Course.class_parts),
        selectinload(Course.periods),
        selectinload(Course.classroom_requirements)
        .selectinload(CourseClassroomRequirement.classroom).selectinload(Classroom.children_classrooms),
    ]


def course_placement_load_options() -> list:
    """
    Chargement en lot des cours du problème (audit d'architecture, BACK-1 point 2) : chaque relation
    lue par la collecte l'est en UNE requête pour tous les cours (`selectinload`), au lieu d'une
    requête par cours et par relation — environ 10 000 requêtes pour la base de démonstration,
    à chaque score, aide au placement ou lecture du problème. Les cours enfants (cours composés,
    lus par la collecte des sites) avec les mêmes relations ; un niveau plus bas (rare), à la
    demande.
    """
    return [*_course_relations(), selectinload(Course.children).options(*_course_relations())]


def gather_course_placement_data(
    db: Session, school_id: Optional[int] = None, course_ids: Optional[Iterable[int]] = None,
    soft_freeze: bool = False,
) -> CoursePlacementProblemData:
    """
    `school_id`/`course_ids`/`soft_freeze` : périmètre du calcul (voir `PlacementScope`) — sans
    eux, tous les cours non épinglés sont déplaçables.

    Domaine COURSE_PLACEMENT (voir plan salles §2) : ne couvre que timeslot/week_type. La salle
    n'est pas une variable de décision ici ; elle devient une ressource contrainte via
    `CourseData.leaf_classroom_ids` (salle-feuille précise) et `GroupDemandData` (besoin de
    groupe), tous deux lus directement depuis les classroom_requirements du cours PARENT — la
    cascade décrémentée (CourseClassroomRequirement) garantit déjà que cette collection est
    correcte, pas d'agrégation bespoke à faire ici.
    """
    db_teachers = db.execute(select(Teacher)).scalars().unique().all()
    db_non_teaching_staffs = db.execute(select(NonTeachingStaff)).scalars().unique().all()
    # Effectifs prévus par MEF (demi-pension) chargés avec les classes, en une requête.
    db_divisions = db.execute(select(Division).options(selectinload(Division.mef_links))).scalars().unique().all()

    db_timeslots = Timeslot.get_active_timeslots(db)

    # IMPORTANT : Le solveur ne travaille QUE sur les cours de premier niveau.
    # Les cours simples enfants (qui subdivisent un cours composé) sont uniquement
    # utilisés pour l'affichage et le détail des ressources. Le placement global sur
    # la grille horaire est géré exclusivement au niveau du cours parent.
    db_courses = db.execute(
        select(Course).filter(Course.parent_id == None).options(*course_placement_load_options())
    ).scalars().unique().all()
    # Périmètre (PlacementScope) : un cours gelé ET non placé n'occupe aucune ressource, il est
    # laissé hors du problème. L'y garder épinglé « à vide » le ferait compter par la contrainte
    # dure des cours non placés (penalize_unassigned_course, qui ne regarde pas l'épinglage) :
    # aucune solution ne serait jamais faisable, et le calcul tournerait jusqu'à son plafond au
    # lieu de s'arrêter à la première solution faisable. Vaut pour les deux périmètres : cours
    # d'un autre établissement, cours hors de la sélection.
    scope = PlacementScope.build(db, school_id, course_ids, soft_freeze)
    db_courses = [c for c in db_courses if scope.is_movable(c) or c.timeslot_id is not None]
    # Gel souple : la sélection en tête, pour que l'heuristique de construction de Timefold la
    # place avant de reconstruire les cours gelés (voir PlacementScope) ; sans effet pour
    # SolverForge, où les cours gelés partent placés. Tri stable : l'ordre reste sinon inchangé.
    if scope.soft_freeze:
        db_courses.sort(key=lambda c: not scope.is_movable(c))
    kept_course_ids = {c.id for c in db_courses}
    db_links = db.execute(select(ClassPartLink)).scalars().unique().all()
    db_preferences = db.execute(select(ResourcePreference).options(selectinload(ResourcePreference.periods))).scalars().unique().all()
    db_constraints = db.execute(select(ResourceConstraint)).scalars().unique().all()
    db_course_constraints = db.execute(
        select(CourseToCourseConstraint).options(selectinload(CourseToCourseConstraint.courses))
    ).scalars().unique().all()
    db_periods = db.execute(select(Period)).scalars().unique().all()
    detached_by_course = gather_detached_students(db)

    teachers_map = {t.id: TeacherData(t.id, t.display_name) for t in db_teachers}
    non_teaching_staffs_map = {s.id: NonTeachingStaffData(s.id, s.first_name, s.last_name) for s in db_non_teaching_staffs}
    if TYPE_CHECKING:
        # Vu avec ce que timetable_base lui ajoute (core/modules/extension.py, « Typage »).
        from backend.app.modules.timetable_base.models.school import SchoolTimetable as School
    else:
        from backend.app.modules.base_school.models.school import School
    sch_limits = {}
    if school_id is not None:
        school_obj = db.execute(select(School).filter(School.id == school_id)).scalars().first()
        if school_obj:
            sch_limits["day"] = school_obj.max_pedagogic_weight_per_day
            sch_limits["morning"] = school_obj.max_pedagogic_weight_per_morning
            sch_limits["afternoon"] = school_obj.max_pedagogic_weight_per_afternoon

    divisions_map = {d.id: DivisionData(
        id=d.id,
        name=d.name,
        max_pedagogic_weight_per_day=sch_limits.get("day"),
        max_pedagogic_weight_per_morning=sch_limits.get("morning"),
        max_pedagogic_weight_per_afternoon=sch_limits.get("afternoon")
    ) for d in db_divisions}
    from backend.app.core.models.system_setting import SystemSetting
    # Paramètres de la grille lus en une requête (audit d'architecture, BACK-8 point 3).
    grid_settings = SystemSetting.get_system_setting_values(db, (
        "STANDARD_TIMESLOT_DURATION", "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT",
        "HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT",
    ))
    std_duration_min = int(grid_settings["STANDARD_TIMESLOT_DURATION"])

    # Récréations (matin/après-midi) : valeur globale à la grille, pas par jour/créneau — repli
    # sur None si le réglage n'a volontairement aucune valeur (voir Course.forbid_break_overlap).
    morning_break_raw = grid_settings["HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT"]
    morning_break_minutes = int(morning_break_raw) if morning_break_raw and morning_break_raw.isdigit() else None
    afternoon_break_raw = grid_settings["HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT"]
    afternoon_break_minutes = int(afternoon_break_raw) if afternoon_break_raw and afternoon_break_raw.isdigit() else None

    # Fin de journée par jour : lue sur GridDaySettings (source d'autorité de l'heure de
    # fermeture, voir Course.validate_placement_conflicts) — repli sur le dernier créneau posé
    # + durée standard uniquement si la grille n'a pas encore été configurée pour ce jour.
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
    day_settings_by_day = {gds.day_of_week: gds for gds in db.execute(select(GridDaySettings)).scalars().all()}
    max_minutes_by_day: dict[int, int] = {}
    for ts in db_timeslots:
        if ts.day_of_week not in max_minutes_by_day or ts.minutes_from_midnight > max_minutes_by_day[ts.day_of_week]:
            max_minutes_by_day[ts.day_of_week] = ts.minutes_from_midnight
    end_of_day_by_day = {}
    for day, max_minutes in max_minutes_by_day.items():
        gds = day_settings_by_day.get(day)
        if gds and gds.hour_day_end_minutes_after_midnight is not None:
            end_of_day_by_day[day] = gds.hour_day_end_minutes_after_midnight
        else:
            end_of_day_by_day[day] = max_minutes + std_duration_min

    # Un seul calcul (valeur globale à la grille, pas par jour/par créneau — voir
    # Timeslot.get_noon_boundary_minutes) plutôt qu'un appel par créneau dans la compréhension
    # ci-dessous : évite N requêtes SQL identiques.
    noon_boundary_minutes = Timeslot.get_noon_boundary_minutes(db)
    timeslots_map = {ts.id: TimeslotData(ts.id, ts.day_of_week, ts.minutes_from_midnight, end_of_day_by_day[ts.day_of_week], noon_boundary_minutes, morning_break_minutes, afternoon_break_minutes) for ts in db_timeslots}

    links_list = [ClassPartLinkData(link.class_part_a_id, link.class_part_b_id) for link in db_links]
    # Un bit par tranche de calendrier, pas par période : deux périodes qui se recouvrent dans le
    # temps (T1 et S1, « Année » et S2…) partagent un bit (voir period_masks.py).
    period_to_mask = build_period_masks(db_periods)

    preferences_list = [
        PreferenceData(
            id=pref.id,
            resource_type=pref.resource_type,
            resource_id=pref.resource_id,
            timeslot_id=pref.timeslot_id,
            preference_level=pref.preference_level,
            week_type=pref.week_type,
            period_ids=[p.id for p in pref.periods],
            period_mask=combined_period_mask(period_to_mask, (p.id for p in pref.periods))
        ) for pref in db_preferences
    ]
    # Sentinelle catch-all pour classroom_group_capacity (constraints.py) : sans elle, la
    # jointure group_demands x courses x preferences perdrait toute demande sans AUCUNE
    # préférence Unsuited applicable (jointure interne classique) — voir plan salles §2.2b et le
    # spike `spike_group_capacity_unsuited_3way.py`. resource_id=-1 : jamais un vrai id de
    # Classroom (toujours positif, auto-incrémenté).
    preferences_list.append(PreferenceData(
        id=-1, resource_type="__SENTINEL__", resource_id=-1, timeslot_id=-1,
        preference_level="Neutral", week_type="W", period_ids=[], period_mask=0,
    ))
    constraints_list = [
        ResourceConstraintData(
            id=rc.id,
            resource_type=rc.resource_type,
            resource_id=rc.resource_id,
            is_optional=False,  # Default for ResourceConstraint since it doesn't have it
            max_hours_per_day=rc.max_hours_per_day,
            max_hours_per_half_day=None,
            max_hours_per_am=rc.max_hours_per_am,
            max_hours_per_pm=rc.max_hours_per_pm,
            max_presence_days_per_week=rc.max_presence_days_per_week,
            max_presence_hours_per_day=rc.max_presence_hours_per_day,
            late_start_days_per_week=rc.late_start_days_per_week,
            late_start_time=rc.late_start_time,
            early_end_days_per_week=rc.early_end_days_per_week,
            early_end_time=rc.early_end_time,
            min_free_days_per_week=rc.min_free_days_per_week,
            min_free_half_days_per_week=rc.min_free_half_days_per_week,
            max_worked_am_per_week=rc.max_worked_am_per_week,
            max_worked_pm_per_week=rc.max_worked_pm_per_week,
            only_one_half_day_per_day=bool(rc.only_one_half_day_per_day),
            max_gap_hours_per_week=rc.max_gap_hours_per_week if rc.max_gap_hours_per_week is not None else 2
        ) for rc in db_constraints
    ] + [
        ResourceConstraintData(
            id=-rc.id,
            resource_type="Subject",
            resource_id=rc.target_subject_a_id,
            target_subject_a_id=rc.target_subject_a_id,
            is_optional=rc.is_optional,
            target_subject_b_id=rc.target_subject_b_id,
            incompatible_same_half_day=bool(rc.incompatible_same_half_day),
            incompatible_same_day=bool(rc.incompatible_same_day),
            incompatible_two_consecutive_days=bool(rc.incompatible_two_consecutive_days),
            min_free_half_days_between=rc.min_free_half_days_between,
            prevent_consecutive_a_then_b=bool(rc.prevent_consecutive_a_then_b),
            prevent_consecutive_b_then_a=bool(rc.prevent_consecutive_b_then_a),
            max_hours_per_day=rc.max_hours_per_day,
            max_hours_per_half_day=rc.max_hours_per_half_day,
            # `.name`, PAS `.value` : SQLAlchemy stocke un `Enum` Python par le NOM du membre
            # (`B_BEFORE_A`), pas par sa valeur (`WeeklyOrderEnum.B_BEFORE_A.value ==
            # "b_before_a"`, en minuscules dans la définition de la classe) — vérifié
            # empiriquement par un aller-retour BDD. `constraints.py` (subject_weekly_order_*/
            # subject_max_separation_successive_days_*) compare contre des littéraux MAJUSCULES
            # (`"B_BEFORE_A"`, `"SUCCESSIVE_DAYS"`), donc `.value` ici produisait une chaîne qui
            # ne correspondait JAMAIS à ce qui est réellement stocké — ces 4 contraintes ne se
            # déclenchaient donc jamais en production. `group_course_order` était déjà correct en
            # pratique (`GroupCourseOrderEnum` a des valeurs MAJUSCULES identiques à leurs noms),
            # mais harmonisé en `.name` ici aussi par cohérence/robustesse.
            weekly_order=rc.weekly_order.name if rc.weekly_order else "NONE",
            group_course_order=rc.group_course_order.name if rc.group_course_order else "NONE",
            max_separation=rc.max_separation.name if rc.max_separation else "NONE",
            division_ids=[d.id for d in rc.divisions] if rc.divisions else [],
            max_hours_per_am=None,
            max_hours_per_pm=None,
            max_presence_days_per_week=None,
            max_presence_hours_per_day=None,
            late_start_days_per_week=None,
            late_start_time=None,
            early_end_days_per_week=None,
            early_end_time=None,
            min_free_days_per_week=None,
            min_free_half_days_per_week=None,
            max_worked_am_per_week=None,
            max_worked_pm_per_week=None,
            only_one_half_day_per_day=False,
            max_gap_hours_per_week=2
        ) for rc in db.execute(
            select(SubjectToSubjectConstraint).options(selectinload(SubjectToSubjectConstraint.divisions))
        ).scalars().unique().all()
    ]
    grid_day_count = len({ts.day_of_week for ts in db_timeslots}) or 5
    for constraint in constraints_list:
        constraint.grid_day_count = grid_day_count

    # Une contrainte entre cours ne garde que les cours présents dans le problème (voir le
    # périmètre plus haut) ; réduite à moins de deux cours, elle ne relie plus rien.
    course_constraints_list = []
    for cc in db_course_constraints:
        constrained_ids = [c.id for c in cc.courses if c.id in kept_course_ids]
        if len(constrained_ids) < 2:
            continue
        course_constraints_list.append(CourseToCourseConstraintData(
            id=cc.id,
            type=cc.type,
            scope=cc.scope or "SLOT",
            custom_half_days=cc.custom_half_days,
            course_ids=constrained_ids,
            is_optional=cc.is_optional,
            label=cc.label
        ))

    if TYPE_CHECKING:
        # Vu avec ce que timetable_base lui ajoute (core/modules/extension.py, « Typage »).
        from backend.app.modules.timetable_base.models.subject import SubjectTimetable as Subject
    else:
        from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.classroom_closure import leaf_classroom_ids_under_many

    # Une requête pour les salles-feuilles de tous les groupes de salles demandés, une pour le poids
    # pédagogique de toutes les matières (au lieu d'une par cours).
    leaves_by_group = leaf_classroom_ids_under_many(db, {
        r.classroom_id for c in db_courses for r in c.classroom_requirements if r.classroom.children_classrooms
    })
    pedagogic_weight_by_subject = dict(db.execute(select(Subject.id, Subject.pedagogic_weight)).tuples().all())

    courses_list = []
    group_demands_list = []
    for c in db_courses:
        # Périmètre (PlacementScope : autre établissement, hors sélection) : un cours hors
        # périmètre est épinglé pour ne pas être déplacé — il est forcément placé, les autres ont
        # été laissés hors du problème plus haut. write_back ne le réécrit pas non plus. Gel
        # souple : un cours hors sélection de l'établissement n'est pas épinglé mais pénalisé
        # s'il bouge (move_penalized), sauf s'il est épinglé lui-même.
        soft_frozen = scope.is_soft_frozen(c) and not c.is_pinned
        is_pinned = c.is_pinned or not (scope.is_movable(c) or soft_frozen)

        # Salle (voir plan salles §2.1) : leaf_classroom_ids est un simple fait, pas une variable
        # de décision — pas de risque "pinned to null" ici (contrairement à l'ancien classroom),
        # donc pas de salle virtuelle nécessaire pour un cours épinglé sans salle.
        leaf_classroom_ids = [
            r.classroom_id for r in c.classroom_requirements if not r.classroom.children_classrooms
        ]
        for r in c.classroom_requirements:
            if not r.classroom.children_classrooms:
                continue  # salle-feuille précise, déjà comptée ci-dessus
            group_demands_list.append(GroupDemandData(
                course_id=c.id,
                demand_key=f"{c.id}:{r.classroom_id}",
                group_id=r.classroom_id,
                needed_count=r.quantity,
                group_leaf_ids=leaves_by_group.get(r.classroom_id, []),
            ))

        # Charger week_type et class_part_ids
        # Phase C (voir attribution_week_type_auto.md, Échanges 17-19) : tout cours dont le
        # week_type BDD (c.week_type — agrégat _sync_parent_week_type pour un cours composé)
        # est A, B ou Q reçoit un vrai choix {A, B} au solveur ; W reste seul et intact
        # (aucun cours W ne doit jamais devenir A/B, voir spec.md). Ceci s'applique aussi bien
        # aux cours composés qu'aux cours simples : _sync_parent_week_type garantit qu'un
        # parent composé n'affiche A/B/Q QUE si TOUS ses enfants partagent uniformément cette
        # même valeur — la cascade au write-back peut donc reporter sans ambiguïté la lettre
        # choisie par le solveur à tous les enfants.
        # Valeur de départ : None pour un cours Q (un spike dédié a confirmé qu'une valeur hors
        # du range déclaré, ex: laisser "Q" avec un range ["A","B"], n'est pas réévaluée par le
        # solveur et peut y rester bloquée ; None est en revanche pris en charge nativement,
        # comme timeslot/classroom, avec un résultat final identique quelle que soit la valeur
        # de départ légale choisie — le pré-semage n'apporte donc rien et a été retiré). Pour un
        # cours déjà résolu A/B, la valeur de départ reste sa valeur actuelle (point de départ
        # naturel pour la recherche, comme pour classroom, § 12.B d'architecture.md) — rien
        # n'empêche pour autant le solveur de la faire basculer si c'est meilleur.
        original_week_type = c.week_type.value
        if original_week_type == "W":
            week_type = "W"
            week_type_range = ["W"]
        elif original_week_type == "Q":
            week_type = None
            week_type_range = ["A", "B"]
        else:
            week_type = original_week_type
            week_type_range = ["A", "B"]

        # Même risque que pour classroom ci-dessus, pour la même raison : week_type n'autorise
        # pas non plus l'absence de valeur ("pinned to null..."). None est sans risque pour un
        # cours Q non épinglé (CH le réévalue), mais un cours épinglé n'est JAMAIS réévalué — y
        # laisser None le bloquerait dans un état illégal. Contrairement à classroom, pas besoin
        # d'une valeur virtuelle hors range : week_type_range[0] (A ou B, un simple label sans
        # notion d'unicité globale comme un id de salle) ne peut jamais créer de conflit fantôme
        # — la comparaison de semaine ne compte de toute façon que pour des cours qui se
        # chevauchent réellement en temps (_courses_overlap_in_time exclut déjà tout cours non
        # placé, timeslot=None y compris).
        if is_pinned and week_type is None:
            week_type = week_type_range[0]
        class_part_ids = []
        division_ids = set([d.id for d in c.divisions]) if c.divisions else set()

        if c.groups:
            for grp in c.groups:
                for cp in grp.class_parts:
                    class_part_ids.append(cp.id)
                    if cp.division_id:
                        division_ids.add(cp.division_id)
        if c.divisions:
            for div in c.divisions:
                for part in div.partitions:
                    class_part_ids.extend([cp.id for cp in part.class_parts])

        if c.class_parts:
            for cp in c.class_parts:
                class_part_ids.append(cp.id)
                if cp.division_id:
                    division_ids.add(cp.division_id)

        class_part_ids = list(set(class_part_ids))

        pedagogic_weight = (pedagogic_weight_by_subject.get(c.subject_id) or 0.0) if c.subject_id else 0.0

        p_ids = (
            [p.id for p in c.periods]
            if c.periods
            else (
                [p.id for p in db_periods if p.period_type_id == c.period_type_id]
                if c.period_type_id
                else [p.id for p in db_periods]
            )
        )
        courses_list.append(CourseData(
            id=c.id,
            subject_id=c.subject_id,
            teacher_ids=[t.id for t in c.teachers if t.id in teachers_map],
            non_teaching_staff_ids=[s.id for s in c.non_teaching_staffs if s.id in non_teaching_staffs_map],
            division_ids=[d.id for d in c.divisions if d.id in divisions_map],
            timeslot_id=c.timeslot_id if c.timeslot_id else None,
            leaf_classroom_ids=leaf_classroom_ids,
            is_pinned=is_pinned,
            move_penalized=soft_frozen,
            forbid_break_overlap=c.forbid_break_overlap,
            original_timeslot_id=c.timeslot_id,
            parent_id=getattr(c, 'parent_id', None),
            pedagogic_weight_total=pedagogic_weight * (c.duration_minutes / 60.0),
            week_type=week_type,
            week_type_range=week_type_range,
            class_part_ids=class_part_ids,
            all_division_ids=list(division_ids),
            is_full_class=(len(c.divisions) > 0 and len(c.groups) == 0 and len(c.class_parts) == 0),
            period_ids=p_ids,
            period_mask=combined_period_mask(period_to_mask, p_ids),
            duration_minutes=c.duration_minutes,
            detached_students=detached_by_course.get(c.id, []),
        ))

    if ORDER_COURSES_BY_DIFFICULTY:
        courses_list = order_courses_for_construction(courses_list, preferences_list, list(timeslots_map.values()))

    half_board = gather_half_board_data(db, courses_list, db_divisions)
    for course in courses_list:
        course.half_board_profile_ids = sorted(half_board.profile_ids_by_course.get(course.id, []))
    sites = gather_sites_data(db, db_courses, db_divisions, list(timeslots_map.values()))
    for course in courses_list:
        course.site_segments = sites.segments_by_course.get(course.id, [])
    occupancy = gather_occupancy_data(db, db_courses)
    for course in courses_list:
        course.teacher_segments = occupancy.teacher_segments_by_course.get(course.id, [])
        course.audience_segments = occupancy.audience_segments_by_course.get(course.id, [])

    return CoursePlacementProblemData(
        half_board_services=half_board.services,
        half_board_profiles=half_board.profiles,
        half_board_exempt_teacher_ids=half_board.exempt_teacher_ids,
        half_board_exempt_division_ids=half_board.exempt_division_ids,
        half_board_step_minutes=half_board.step_minutes,
        half_board_balance=half_board.balance,
        sites_active=sites.active,
        site_travels=sites.travels,
        site_units=sites.units,
        site_teacher_max_changes=sites.teacher_max_changes,
        site_pause_minutes=sites.pause_minutes,
        site_step_minutes=sites.step_minutes,
        site_unknown_course_ids=sites.unknown_site_course_ids,
        teachers=list(teachers_map.values()),
        non_teaching_staffs=list(non_teaching_staffs_map.values()),
        divisions=list(divisions_map.values()),
        timeslots=list(timeslots_map.values()),
        courses=courses_list,
        class_part_links=links_list,
        preferences=preferences_list,
        resource_constraints=constraints_list,
        course_to_course_constraints=course_constraints_list,
        group_demands=group_demands_list,
    )


def write_back_course_placement_assignments(
    db: Session, school_id: Optional[int], assignments: dict, course_ids: Optional[Iterable[int]] = None,
    soft_freeze: bool = False,
) -> None:
    """Écrit le résultat d'un solve COURSE_PLACEMENT (timeslot + week_type) en base — mutualisée
    entre `timefold_engine/course_placement_adapter.py` et `solverforge_engine/course_placement_
    adapter.py` (plan_migration_multi_solver.md §5.3, annexe point 22) : jusqu'ici dupliquée quasi
    à l'identique entre les deux, chacun lisant l'assignation depuis la forme de `solution` propre
    à son moteur. `assignments` est la forme commune aux deux : `{course_id: (timeslot_id réel ou
    None, week_type)}` — toujours des ids BDD réels, jamais un index interne au moteur (chaque
    adaptateur traduit sa propre forme vers celle-ci avant d'appeler cette fonction).

    ATTENTION ARCHITECTURE : Le solveur n'appelle JAMAIS la méthode Course.update() du CRUDMixin
    pour des raisons de performances (éviter de déclencher des milliers de validations Pydantic/
    Python). Il assigne directement les attributs (Direct Attribute Assignment) et laisse
    l'appelant faire le commit. CONSÉQUENCE : Toute règle métier vérifiée dans
    `Course.validate_placement_conflicts()` (ex: débordement de grille) DOIT obligatoirement être
    dupliquée en tant que contrainte Timefold/SolverForge, sinon l'IA contournera la sécurité lors
    de la sauvegarde. Ne fait PAS le commit — à la charge de l'appelant.
    """
    scope = PlacementScope.build(db, school_id, course_ids, soft_freeze)
    for course_id, (timeslot_id, week_type) in assignments.items():
        db_course = db.get(Course, course_id)
        if not db_course:
            continue
        # Filet de sécurité (PlacementScope) : un cours hors périmètre — autre établissement, hors
        # de la sélection — est déjà épinglé (donc jamais réellement déplacé, voir
        # gather_course_placement_data) — mais on n'écrit quand même jamais son résultat en
        # retour, pour ne dépendre d'aucune garantie interne au solveur pour protéger des
        # données qu'on n'est pas censé modifier.
        if not scope.is_writable(db_course):
            continue
        # Gel souple : un cours non choisi ne sort jamais de l'emploi du temps (filet de sécurité ;
        # le moteur l'évite déjà, SOFT_FREEZE_UNPLACED_PENALTY).
        if timeslot_id is None and scope.is_soft_frozen(db_course):
            continue
        db_course._via_crud_mixin_update = True
        db_course.timeslot_id = timeslot_id
        # week_type_before : capturé AVANT l'écriture ci-dessous, pour pouvoir détecter
        # une résolution/permutation réelle (Q->A/B ou A<->B) et déclencher la cascade
        # aux enfants d'un cours composé (voir plus bas) — sans quoi on écraserait la
        # référence nécessaire à la comparaison.
        week_type_before = db_course.week_type.value
        db_course.week_type = week_type
        if db_course.is_composed:
            parent_ts = db.get(Timeslot, db_course.timeslot_id) if db_course.timeslot_id else None
            week_type_changed = week_type != week_type_before
            for child in db_course.children:
                child._via_crud_mixin_update = True
                if parent_ts:
                    child.timeslot_id = parent_ts.get_offset_timeslot(db, child.parent_timeslot_offset)
                else:
                    child.timeslot_id = None
                if week_type_changed:
                    child.week_type = week_type
                child.recompute_status()
        db_course.recompute_status()
