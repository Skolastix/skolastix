"""
Collecte neutre de données pour CLASSROOM_ASSIGNMENT (plan_migration_multi_solver.md §2.1.a,
exécuté maintenant que le portage Rust de ce domaine est intégralement validé — §2.2 point 5 du
plan). Même principe que `course_placement_common.py` : toute la lecture SQLAlchemy et les règles
métier vivent ici, en dataclasses neutres (zéro import Timefold) ; `timefold_engine/classroom_
assignment_adapter.py::_build_classroom_assignment_problem` ET le futur adaptateur SolverForge
font chacun leur propre conversion mécanique depuis `gather_classroom_assignment_data`, sans
dupliquer la lecture elle-même.

`_effective_timeslot_and_fields`/`_effective_headcount` : déplacées ici TELLES QUELLES depuis
`timefold_engine/classroom_assignment_adapter.py` — déjà génériques (ni l'une ni l'autre n'importe
Timefold, `_effective_timeslot_and_fields` retourne un `Timeslot` ORM, `_effective_headcount` un
`int`), prévu dès §1.1 pour ce déplacement.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.classroom_closure import leaf_classroom_ids_under
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.timetable_base.models.preference import ResourcePreference
from backend.app.modules.timetable_solver.models.course_placement_common import PreferenceData
from backend.app.modules.timetable_solver.models.period_masks import build_period_masks, combined_period_mask


def _effective_timeslot_and_fields(db: Session, course: Course):
    """
    Timeslot effectif d'un cours (parent ou enfant, voir plan salles §3.1) : celui du cours
    lui-même s'il en a un, sinon celui de son parent décalé de parent_timeslot_offset (voir
    Timeslot.get_offset_timeslot, déjà utilisé par le write-back COURSE_PLACEMENT pour la même
    raison). Retourne None si aucun timeslot résolu (ni le cours, ni son parent) — la ligne doit
    alors être exclue du domaine.
    """
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    if course.timeslot_id:
        return db.get(Timeslot, course.timeslot_id)
    if course.parent_id:
        parent = course.parent
        if parent and parent.timeslot_id:
            parent_ts = db.get(Timeslot, parent.timeslot_id)
            if parent_ts:
                offset_ts_id = parent_ts.get_offset_timeslot(db, course.parent_timeslot_offset)
                if offset_ts_id:
                    return db.get(Timeslot, offset_ts_id)
    return None


def _effective_headcount(course: Course) -> Optional[int]:
    """Somme des effectifs des ressources d'audience du cours (division/groupe) — None si le
    cours n'a ni l'un ni l'autre (pas de vérification de capacité possible, voir plan §3.3)."""
    total = 0
    has_audience = False
    for d in course.divisions:
        total += d.student_count or 0
        has_audience = True
    for g in course.groups:
        total += g.student_count or 0
        has_audience = True
    return total if has_audience else None


@dataclass
class ClassroomData:
    id: int
    name: str
    capacity: Optional[int] = None


@dataclass
class FixedRoomBookingData:
    classroom_id: int
    day_of_week: int
    minutes_from_midnight: int
    duration_minutes: int
    week_type: str
    period_mask: int = 0
    teacher_ids: List[int] = field(default_factory=list)
    division_ids: List[int] = field(default_factory=list)


@dataclass
class RoomAssignmentData:
    id: int
    course_id: int
    day_of_week: int
    minutes_from_midnight: int
    duration_minutes: int
    week_type: str
    timeslot_id: int
    period_mask: int = 0
    teacher_ids: List[int] = field(default_factory=list)
    division_ids: List[int] = field(default_factory=list)
    teacher_preferred_classroom_ids: List[int] = field(default_factory=list)
    division_preferred_classroom_ids: List[int] = field(default_factory=list)
    effective_headcount: Optional[int] = None
    # Ids BDD réels des salles-feuilles candidates (PAS un index — voir le commentaire de
    # `klepsydrix_solver_core::classroom_assignment::domain.rs` sur l'espace d'index RUST, un
    # détail de la conversion mécanique du futur adaptateur SolverForge, pas de cette collecte).
    candidate_classroom_ids: List[int] = field(default_factory=list)


@dataclass
class ClassroomAssignmentProblemData:
    classrooms: List[ClassroomData]
    fixed_bookings: List[FixedRoomBookingData]
    preferences: List[PreferenceData]
    assignments: List[RoomAssignmentData]
    optimize_target: str = "TEACHER"


def gather_classroom_assignment_data(
    db: Session, school_id: Optional[int] = None, optimize_target: str = "TEACHER"
) -> ClassroomAssignmentProblemData:
    """
    Domaine CLASSROOM_ASSIGNMENT (plan salles §3.4) : une `RoomAssignmentData` par unité de besoin
    (quantity) de chaque `CourseClassroomRequirement` pointant vers un GROUPE, sur n'importe quel
    cours (parent ou enfant, §3.1 — la cascade décrémentée garantit déjà que la quantité stockée
    est correcte). Extraction MÉCANIQUE de `timefold_engine/classroom_assignment_adapter.py::
    _build_classroom_assignment_problem` — même lecture SQLAlchemy et mêmes règles métier, zéro
    changement de comportement, seules les dataclasses de sortie diffèrent (neutres, zéro import
    Timefold).
    """
    query = select(Course)
    if school_id is not None:
        query = query.filter(Course.school_id == school_id)
    all_courses = db.execute(query).scalars().unique().all()

    assignments: List[RoomAssignmentData] = []
    fixed_bookings: List[FixedRoomBookingData] = []
    candidate_classroom_ids_by_group = {}
    all_classrooms_seen = {}
    period_to_mask: Optional[dict[int, int]] = None

    for course in all_courses:
        effective_ts = _effective_timeslot_and_fields(db, course)
        if effective_ts is None:
            continue

        week_type_value = course.week_type.value if hasattr(course.week_type, "value") else course.week_type
        period_mask = 0  # aligné sur la valeur par défaut utilisée côté COURSE_PLACEMENT pour un cours sans période explicite ; voir note ci-dessous.
        if course.periods:
            # Mêmes tranches de calendrier que gather_course_placement_data (period_masks.py) :
            # une fonction pure partagée, pas un fait partagé — les deux domaines restent
            # indépendants. Construites une seule fois, au premier cours qui en a besoin.
            if period_to_mask is None:
                from backend.app.modules.base_school.models.period import Period
                period_to_mask = build_period_masks(db.execute(select(Period)).scalars().unique().all())
            period_mask = combined_period_mask(period_to_mask, (p.id for p in course.periods))

        teacher_ids = [t.id for t in course.teachers]
        division_ids = [d.id for d in course.divisions]
        teacher_preferred_ids = [t.preferred_classroom_id for t in course.teachers if t.preferred_classroom_id is not None]
        division_preferred_ids = [d.preferred_classroom_id for d in course.divisions if d.preferred_classroom_id is not None]
        effective_headcount = _effective_headcount(course)

        for req in course.classroom_requirements:
            if req.quantity <= 0:
                continue
            classroom = req.classroom
            if not classroom.children_classrooms:
                # Salle-feuille précise : occupation déjà connue, pas une RoomAssignmentData à
                # résoudre — devient un fait FixedRoomBookingData (voir plus bas).
                continue

            if req.classroom_id not in candidate_classroom_ids_by_group:
                leaf_ids = leaf_classroom_ids_under(db, req.classroom_id)
                for leaf_id in leaf_ids:
                    if leaf_id not in all_classrooms_seen:
                        leaf_classroom = db.get(Classroom, leaf_id)
                        # Lue dans la table de fermeture, dont les clés étrangères suppriment en
                        # cascade les lignes d'une salle supprimée.
                        assert leaf_classroom is not None
                        all_classrooms_seen[leaf_id] = ClassroomData(
                            id=leaf_classroom.id, name=leaf_classroom.name, capacity=leaf_classroom.capacity
                        )
                candidate_classroom_ids_by_group[req.classroom_id] = list(leaf_ids)

            candidate_classroom_ids = candidate_classroom_ids_by_group[req.classroom_id]

            for unit_index in range(req.quantity):
                assignments.append(RoomAssignmentData(
                    id=req.id * 100 + unit_index,
                    course_id=course.id,
                    day_of_week=effective_ts.day_of_week,
                    minutes_from_midnight=effective_ts.minutes_from_midnight,
                    duration_minutes=course.duration_minutes,
                    week_type=week_type_value,
                    period_mask=period_mask,
                    timeslot_id=effective_ts.id,
                    teacher_ids=teacher_ids,
                    division_ids=division_ids,
                    teacher_preferred_classroom_ids=teacher_preferred_ids,
                    division_preferred_classroom_ids=division_preferred_ids,
                    effective_headcount=effective_headcount,
                    candidate_classroom_ids=candidate_classroom_ids,
                ))

        for req in course.classroom_requirements:
            classroom = req.classroom
            if classroom.children_classrooms:
                continue  # groupe, déjà traité ci-dessus
            fixed_bookings.append(FixedRoomBookingData(
                classroom_id=req.classroom_id,
                day_of_week=effective_ts.day_of_week,
                minutes_from_midnight=effective_ts.minutes_from_midnight,
                duration_minutes=course.duration_minutes,
                week_type=week_type_value,
                period_mask=period_mask,
                teacher_ids=teacher_ids,
                division_ids=division_ids,
            ))
            if req.classroom_id not in all_classrooms_seen:
                all_classrooms_seen[req.classroom_id] = ClassroomData(
                    id=classroom.id, name=classroom.name, capacity=classroom.capacity
                )

    db_preferences = db.execute(select(ResourcePreference)).scalars().unique().all()
    preferences_list = [
        PreferenceData(
            id=pref.id,
            resource_type=pref.resource_type,
            resource_id=pref.resource_id,
            timeslot_id=pref.timeslot_id,
            preference_level=pref.preference_level,
            week_type=pref.week_type,
            period_ids=[],
            period_mask=0,
        ) for pref in db_preferences
    ]

    return ClassroomAssignmentProblemData(
        classrooms=list(all_classrooms_seen.values()),
        fixed_bookings=fixed_bookings,
        preferences=preferences_list,
        assignments=assignments,
        optimize_target=optimize_target,
    )


def write_back_classroom_assignment_requirements(db: Session, assignments: dict) -> None:
    """Écrit le résultat d'un solve CLASSROOM_ASSIGNMENT en base — mutualisée entre `timefold_
    engine/classroom_assignment_adapter.py` et `solverforge_engine/classroom_assignment_adapter.py`
    (plan_migration_multi_solver.md §5.3, annexe point 22) : jusqu'ici dupliquée quasi à l'identique
    entre les deux. `assignments` est la forme commune : `{assignment_id: classroom_id réel ou
    None}` — toujours un id BDD réel, jamais un index interne au moteur (chaque adaptateur traduit
    sa propre forme vers celle-ci avant d'appeler cette fonction).

    Mécanisme de sortie de domaine (Option 1, décidée en amont) : chaque assignation résolue passe
    par `CourseClassroomRequirement.create()`/`update()` (CRUDMixin normal, PAS une écriture
    directe) pour que la cascade de décrémentation (§1.5) se déclenche naturellement. Ne fait PAS
    le commit — à la charge de l'appelant.

    Toujours une scission (jamais de transformation en place) : `classroom_id` est immuable après
    création (voir `CourseClassroomRequirement._validate_classroom_id_immutable`) — une ligne de
    groupe résolue devient donc systématiquement une NOUVELLE ligne précise à `quantity=1`, la
    ligne d'origine étant décrémentée (ou supprimée si elle tombe à 0). `_skip_ancestor_decrement=
    True` sur la nouvelle ligne : cette unité de besoin a déjà été décomptée auprès d'un éventuel
    ancêtre au moment de la création de la ligne d'origine (voir `_cascade_decrement_parent_group_
    line`) — la recompter ici la compterait deux fois pour un seul besoin réel (bug déjà corrigé)."""
    for assignment_id, classroom_id in assignments.items():
        if classroom_id is None:
            continue
        req_id = assignment_id // 100
        req = db.get(CourseClassroomRequirement, req_id)
        if req is None:
            continue  # ligne déjà transformée lors d'une itération précédente
        CourseClassroomRequirement.create(db, {
            "course_id": req.course_id,
            "classroom_id": classroom_id,
            "quantity": 1,
            "_skip_ancestor_decrement": True,
            # Résultat d'un calcul : pas de revalidation des chevauchements (audit SEP-1, écarté).
            "_solver_result": True,
        })
        if req.quantity > 1:
            req.update(db, {"quantity": req.quantity - 1})
        else:
            req.delete(db)
