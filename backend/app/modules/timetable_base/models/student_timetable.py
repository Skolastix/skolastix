"""
Emploi du temps effectif d'un élève (spec.md, « Élèves détachés et aménagements d'emploi du
temps », § « Emploi du temps effectif d'un élève ») — **le seul** calcul de ce qu'un élève suit
réellement, à une date donnée :

1. les cours de sa **structure** : ceux qui visent sa classe, ou une de ses parties de classe en
   cours (directement ou par un groupe, dont les parties sont recopiées sur le cours) ;
2. **plus** les cours où il est **détaché** (ligne active à cette date) ;
3. **moins**, pour chaque cours de la structure, sa plage commune (heures et semaines) avec un cours
   où il est détaché — la règle de priorité ;
4. **moins** les cours **non suivis** (ligne active à cette date), en entier.

Le résultat est une liste de **morceaux** : un cours, son jour, ses heures réellement suivies et ses
semaines. Les morceaux ne se chevauchent jamais (règle de priorité) et tombent sur les multiples du
pas horaire, comme les cours eux-mêmes (architecture.md § 10.C).

Seuls les cours réels comptent (simples ou enfants), jamais un cours composé parent, qui n'est
qu'un conteneur ; un cours est actif à une date s'il n'a pas de période, ou si l'une de ses
périodes la contient.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Iterable, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.course import Course

ALL_WEEKS = frozenset({"A", "B"})

KIND_STRUCTURE = "structure"
KIND_DETACHED = "detached"

MENTION_DETACHED = "detached"
MENTION_PARTIAL = "partial"


@dataclass(frozen=True)
class CourseSlot:
    day_of_week: int
    start: int
    end: int
    weeks: frozenset


@dataclass
class TimetableFragment:
    """Un morceau de cours réellement suivi : `start`/`end` en minutes depuis minuit."""
    course: Course
    day_of_week: int
    start: int
    end: int
    weeks: frozenset
    kind: str
    partial: bool = False

    @property
    def week_type(self) -> str:
        return "W" if self.weeks == ALL_WEEKS else next(iter(self.weeks))


def course_weeks(course) -> frozenset:
    week = getattr(course.week_type, "value", course.week_type) or "W"
    if week in ("A", "B"):
        return frozenset({week})
    return ALL_WEEKS


def course_slot(course) -> Optional[CourseSlot]:
    """Jour, heures et semaines d'un cours placé ; None s'il n'est pas placé (ou en quinzaine Q)."""
    timeslot = course.timeslot
    week = getattr(course.week_type, "value", course.week_type)
    if timeslot is None or week == "Q":
        return None
    start = timeslot.minutes_from_midnight
    return CourseSlot(timeslot.day_of_week, start, start + (course.duration_minutes or 0), course_weeks(course))


def is_course_active_on(course, on_date: date) -> bool:
    periods = list(course.periods or [])
    if not periods:
        return True
    return any(p.start_date <= on_date <= p.end_date for p in periods if p.start_date and p.end_date)


def follows_structurally(student, course) -> bool:
    """Même règle que la liste des élèves d'un cours (Course._resolve_students, avant aménagements)."""
    if any(d.id == student.division_id for d in course.divisions):
        return True
    student_parts = {cp.id for cp in student.class_parts}
    return any(cp.id in student_parts for cp in course.class_parts)


def _subtract(intervals: list[tuple[int, int]], cut_start: int, cut_end: int) -> list[tuple[int, int]]:
    result = []
    for start, end in intervals:
        if cut_end <= start or end <= cut_start:
            result.append((start, end))
            continue
        if start < cut_start:
            result.append((start, cut_start))
        if cut_end < end:
            result.append((cut_end, end))
    return result


def remaining_intervals(slot: CourseSlot, detached_slots: Iterable[CourseSlot]) -> dict[str, list[tuple[int, int]]]:
    """Heures d'un cours de la structure qui restent suivies, semaine par semaine, une fois ôtées les
    plages communes avec les cours où l'élève est détaché."""
    remaining = {week: [(slot.start, slot.end)] for week in slot.weeks}
    for other in detached_slots:
        if other.day_of_week != slot.day_of_week:
            continue
        for week in slot.weeks & other.weeks:
            remaining[week] = _subtract(remaining[week], other.start, other.end)
    return remaining


def _fragments_from_remaining(course, slot: CourseSlot, remaining: dict[str, list[tuple[int, int]]]) -> list[TimetableFragment]:
    full = [(slot.start, slot.end)]
    partial = any(remaining[week] != full for week in slot.weeks)
    by_interval: dict[tuple[int, int], set] = {}
    for week, intervals in remaining.items():
        for interval in intervals:
            by_interval.setdefault(interval, set()).add(week)
    return [
        TimetableFragment(course, slot.day_of_week, start, end, frozenset(weeks), KIND_STRUCTURE, partial)
        for (start, end), weeks in sorted(by_interval.items())
    ]


def active_adjustments(db: Session, student_ids: Iterable[int], on_date: date) -> dict[int, list]:
    """Lignes actives à cette date, par élève."""
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment

    ids = list(set(student_ids))
    if not ids:
        return {}
    by_student: dict[int, list] = {}
    from sqlalchemy.orm import selectinload

    # Projet d'accompagnement (dates effectives d'une ligne), cours visé, ses périodes et son créneau
    # (lus par `_split_lines` et `course_slot`) chargés pour toutes les lignes à la fois.
    course = selectinload(StudentCourseAdjustment.course)
    lines = db.query(StudentCourseAdjustment).filter(StudentCourseAdjustment.student_id.in_(ids)).options(
        selectinload(StudentCourseAdjustment.accompaniment_project),
        course.selectinload(_course_model().periods), course.selectinload(_course_model().timeslot)).all()
    for line in lines:
        if line.is_active_on(on_date):
            by_student.setdefault(line.student_id, []).append(line)
    return by_student


def _split_lines(lines: list, on_date: date) -> tuple[list, set[int]]:
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustmentMode

    detached = [line.course for line in lines if line.mode == StudentCourseAdjustmentMode.DETACHED and is_course_active_on(line.course, on_date)]
    not_followed = {line.course_id for line in lines if line.mode == StudentCourseAdjustmentMode.NOT_FOLLOWED}
    return detached, not_followed


def structural_courses(db: Session, student, on_date: date) -> list:
    """Cours de la structure de l'élève actifs à cette date : `_structural_courses_of_students` pour
    ce seul élève."""
    return _structural_courses_of_students(db, [student], on_date).get(student.id, [])


def _structural_courses_of_students(db: Session, students: list, on_date: date, course_options: tuple = ()) -> dict[int, list]:
    """
    Cours de la structure de plusieurs élèves (`{id de l'élève: [cours]}`), mêmes règles que
    `structural_courses` : une requête pour tous les élèves (classes et parties de classe de tous),
    relations lues par la règle chargées en lot, puis le partage élève par élève en mémoire
    (`follows_structurally`). `course_options` : chargements en lot en plus (personnels…).
    """
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.group import ClassPart
    from backend.app.modules.base_school.models.student import Student

    Course = _course_model()
    # Parties de classe actuelles des élèves, en une requête (relation filtrée sur le rattachement
    # en cours, voir StudentClassPartLink).
    db.execute(select(Student).where(Student.id.in_(sorted(s.id for s in students))).options(selectinload(Student.class_parts))).scalars().all()
    division_ids = sorted({s.division_id for s in students if s.division_id is not None})
    part_ids = sorted({cp.id for s in students for cp in s.class_parts})
    conditions = []
    if division_ids:
        conditions.append(Course.divisions.any(Division.id.in_(division_ids)))
    if part_ids:
        conditions.append(Course.class_parts.any(ClassPart.id.in_(part_ids)))
    if not conditions:
        return {s.id: [] for s in students}
    courses = db.query(Course).filter(Course.is_composed == False, or_(*conditions)).options(  # noqa: E712
        selectinload(Course.divisions), selectinload(Course.class_parts),
        selectinload(Course.periods), selectinload(Course.timeslot), *course_options,
    ).all()
    active = [course for course in courses if is_course_active_on(course, on_date)]
    return {student.id: [course for course in active if follows_structurally(student, course)] for student in students}


def effective_timetables(db: Session, students: list, on_date: Optional[date] = None,
                         course_options: tuple = ()) -> dict[int, list[TimetableFragment]]:
    """
    Morceaux de cours suivis par chaque élève à cette date (`{id de l'élève: [morceaux]}`, cours
    placés seulement, triés par jour et heure). Calculé EN LOT : les lignes d'aménagement de tous
    les élèves en une requête, les cours de leur structure en une (et leurs relations en lot),
    jamais une requête par élève — le suivi des heures d'accompagnement d'une liste de projets et sa
    recherche (`accompaniment_hours_batch`) en dépendent. `effective_timetable` en est le cas d'un
    seul élève. `course_options` : chargements en lot en plus sur les cours de la structure.
    """
    on_date = on_date or date.today()
    students = [student for student in students if getattr(student, "id", None) is not None]
    if not students:
        return {}
    adjustments = active_adjustments(db, [student.id for student in students], on_date)
    structural = _structural_courses_of_students(db, students, on_date, course_options)

    result: dict[int, list[TimetableFragment]] = {}
    for student in students:
        detached, not_followed = _split_lines(adjustments.get(student.id, []), on_date)
        detached_slots = [s for s in (course_slot(c) for c in detached) if s is not None]
        fragments: list[TimetableFragment] = []
        for course in structural[student.id]:
            if course.id in not_followed:
                continue
            slot = course_slot(course)
            if slot is None:
                continue
            fragments += _fragments_from_remaining(course, slot, remaining_intervals(slot, detached_slots))
        for course in detached:
            slot = course_slot(course)
            if slot is not None:
                fragments.append(TimetableFragment(course, slot.day_of_week, slot.start, slot.end, slot.weeks, KIND_DETACHED))
        result[student.id] = sorted(fragments, key=lambda f: (f.day_of_week, f.start, sorted(f.weeks)))
    return result


def effective_timetable(db: Session, student, on_date: Optional[date] = None) -> list[TimetableFragment]:
    """Morceaux de cours suivis par l'élève à cette date (cours placés seulement), triés par jour et
    heure : `effective_timetables` pour ce seul élève."""
    return effective_timetables(db, [student], on_date).get(student.id, [])


def timetable_date(db: Session) -> date:
    """Date à laquelle on montre l'emploi du temps effectif d'un élève, à l'impression comme sur la
    grille (spec.md, « Emploi du temps imprimé de l'élève ») : aujourd'hui, ou le premier jour de
    l'année scolaire (début de la plus ancienne période) si elle n'a pas commencé."""
    from sqlalchemy import func as sa_func

    from backend.app.modules.base_school.models.period import Period
    today = date.today()
    first = db.query(sa_func.min(Period.start_date)).scalar()
    return first if first and first > today else today


def placed_fragments(db: Session, student, on_date: date, timeslot_lookup: Optional[dict] = None) -> list[tuple[TimetableFragment, int]]:
    """
    Morceaux de l'emploi du temps effectif posés sur la grille, avec le créneau où chacun commence
    (un morceau tombe toujours sur une ligne de la grille, architecture.md § 10.C). Une seule mise
    en place, pour la grille du visualiseur (filtre « Élèves ») comme pour l'emploi du temps imprimé.
    `timeslot_lookup` : {(jour, minutes): créneau}, à passer quand on traite plusieurs élèves.
    """
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    if timeslot_lookup is None:
        timeslot_lookup = {(t.day_of_week, t.minutes_from_midnight): t for t in db.query(Timeslot).all()}
    placed = []
    for fragment in effective_timetable(db, student, on_date):
        timeslot = timeslot_lookup.get((fragment.day_of_week, fragment.start))
        if timeslot is not None:
            placed.append((fragment, timeslot.id))
    return placed


def fragment_rows(db: Session, student, on_date: Optional[date] = None) -> list[dict]:
    """Morceaux posés sur la grille (placed_fragments), en données pour le visualiseur."""
    on_date = on_date or timetable_date(db)
    rows = []
    for fragment, timeslot_id in placed_fragments(db, student, on_date):
        rows.append({
            "course_id": fragment.course.id,
            "timeslot_id": timeslot_id,
            "day_of_week": fragment.day_of_week,
            "start": fragment.start,
            "duration_minutes": fragment.end - fragment.start,
            "week_type": fragment.week_type,
            "kind": fragment.kind,
            "partial": fragment.partial,
        })
    return rows


def _course_model():
    from backend.app.modules.timetable_base.models.course import Course
    return Course


def structural_students(db: Session, courses: list) -> dict[int, list]:
    """
    Élèves de la STRUCTURE de chaque cours, avant aménagements (`{id du cours: [élèves]}`) : union
    des élèves de ses parties de classe (rattachement actuel, `Student.class_parts`) et de ses
    classes entières — calculé à la demande, jamais stocké. Une requête pour tous les cours, plus
    une pour les parties de classe des élèves trouvés : le coût ne dépend pas du nombre de cours
    (audit BACK-2). Requête de l'ORM ordinaire : les règles de lecture de l'utilisateur s'y
    appliquent. Le moteur de droits (architecture.md) traverse class_parts/divisions directement,
    il ne dépend pas de ce calcul.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from backend.app.modules.base_school.models.group import ClassPart
    from backend.app.modules.base_school.models.student import Student

    wanted = {course.id: ({cp.id for cp in course.class_parts}, {d.id for d in course.divisions}) for course in courses}
    class_part_ids = set().union(*(parts for parts, _divisions in wanted.values())) if wanted else set()
    division_ids = set().union(*(divisions for _parts, divisions in wanted.values())) if wanted else set()
    result: dict[int, list] = {course_id: [] for course_id in wanted}
    if not class_part_ids and not division_ids:
        return result
    conditions = []
    if class_part_ids:
        # Student.class_parts est un viewonly filtré sur le rattachement ACTUEL (end_date NULL,
        # voir StudentClassPartLink) : un élève qui a quitté la partie de classe ne remonte pas
        # dans la liste des élèves du cours.
        conditions.append(Student.class_parts.any(ClassPart.id.in_(sorted(class_part_ids))))
    if division_ids:
        conditions.append(Student.division_id.in_(sorted(division_ids)))
    students = db.execute(
        select(Student).where(or_(*conditions)).order_by(Student.id).options(selectinload(Student.class_parts))
    ).scalars().all()
    student_parts = {student.id: {cp.id for cp in student.class_parts} for student in students}
    for course_id, (parts, divisions) in wanted.items():
        result[course_id] = [
            student for student in students
            if student.division_id in divisions or (parts and student_parts[student.id] & parts)
        ]
    return result


def effective_rosters(db: Session, courses: list, on_date: Optional[date] = None,
                      structure_only: frozenset = frozenset()) -> dict[int, list[tuple[Student, Optional[str]]]]:
    """
    Élèves de chaque cours à cette date, avec leur mention (`{id du cours: [(élève, mention)]}`) :
    `"detached"` (détaché dans ce cours), `"partial"` (cours de sa classe en partie remplacé par un
    cours où il est détaché), ou None. Un élève dont le cours est non suivi, ou entièrement
    remplacé, n'y figure pas. `structure_only` : ids des cours dont on veut les seuls élèves de la
    structure, sans aménagements (un cours composé, simple conteneur : les aménagements visent ses
    enfants, voir Course._compute_rosters).

    Calculé EN LOT (audit BACK-2) : quelques requêtes pour toute une page de cours (élèves de la
    structure, lignes d'aménagement de ces élèves, élèves détachés dans ces cours), jamais une par
    cours. `effective_roster` en est le cas d'un seul cours.
    """
    from sqlalchemy.orm import selectinload

    from backend.app.modules.timetable_base.models.student_course_adjustment import (
        StudentCourseAdjustment,
        StudentCourseAdjustmentMode,
    )

    on_date = on_date or date.today()
    courses = [course for course in courses if getattr(course, "id", None) is not None]
    structural = structural_students(db, courses)
    adjusted = [course for course in courses if course.id not in structure_only]
    student_ids = {student.id for course in adjusted for student in structural[course.id]}
    adjustments = active_adjustments(db, student_ids, on_date)
    detached_lines: dict[int, list] = {}
    if adjusted:
        for line in db.query(StudentCourseAdjustment).filter(
            StudentCourseAdjustment.course_id.in_([course.id for course in adjusted]),
            StudentCourseAdjustment.mode == StudentCourseAdjustmentMode.DETACHED,
        ).options(selectinload(StudentCourseAdjustment.student), selectinload(StudentCourseAdjustment.accompaniment_project)).order_by(StudentCourseAdjustment.id):
            detached_lines.setdefault(line.course_id, []).append(line)

    rosters: dict[int, list[tuple[Student, Optional[str]]]] = {}
    for course in courses:
        if course.id in structure_only:
            rosters[course.id] = [(student, None) for student in structural[course.id]]
            continue
        slot = course_slot(course)
        roster: list[tuple[Student, Optional[str]]] = []
        for student in structural[course.id]:
            lines = adjustments.get(student.id, [])
            detached, not_followed = _split_lines(lines, on_date)
            if course.id in not_followed:
                continue
            mention = None
            if slot is not None and detached:
                detached_slots = [s for s in (course_slot(c) for c in detached) if s is not None]
                remaining = remaining_intervals(slot, detached_slots)
                if not any(remaining[week] for week in slot.weeks):
                    continue
                if any(remaining[week] != [(slot.start, slot.end)] for week in slot.weeks):
                    mention = MENTION_PARTIAL
            roster.append((student, mention))

        seen = {s.id for s, _ in roster}
        for line in detached_lines.get(course.id, []):
            if line.student_id in seen or not line.is_active_on(on_date):
                continue
            roster.append((line.student, MENTION_DETACHED))
            seen.add(line.student_id)
        rosters[course.id] = roster
    return rosters


def effective_roster(db: Session, course, on_date: Optional[date] = None) -> list[tuple[Student, Optional[str]]]:
    """Élèves d'un cours à cette date, avec leur mention : voir `effective_rosters`."""
    return effective_rosters(db, [course], on_date).get(course.id, [])
