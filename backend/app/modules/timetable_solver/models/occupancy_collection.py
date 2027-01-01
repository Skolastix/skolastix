"""
Calcul par séance, étape 1 (specs/proposition_decomposition_cours.md, lot 3 bis : « trous justes,
réservation inchangée ») : la part de la collecte COURSE_PLACEMENT qui dit, pour chaque cours
composé, QUAND chaque ressource y est vraiment occupée — sans aucune dépendance aux moteurs, sur le
modèle de `sites_collection.py`.

Le moteur ne place que les cours de premier niveau et réserve chaque ressource sur tout le bloc du
cours composé : cette réservation ne change pas (les règles de conflit, de charge et le contrôle
d'intégrité lisent toujours le bloc entier). Mais une ressource qui n'a cours que pendant une partie
du bloc attend le reste du temps : c'est un trou, que les règles de trous et les statistiques doivent
compter. La collecte produit donc, pour chaque cours de premier niveau dont les séances n'occupent
pas toutes tout le bloc, des **plages** relatives au début du cours :

- par enseignant : les séances qui le portent (un enseignant qu'aucune séance ne porte garde le bloc
  entier, faute de savoir quand il est occupé) ;
- par séance, son public : classes (directes, et par ses parties et ses groupes) et parties de
  classe, pour les trous des classes (règles) et des profils d'élèves (statistiques).

Un cours simple, et un cours composé dont chaque séance occupe tout le bloc toutes les semaines
(côte à côte, modes 1 et 6 d'EDT sans décalage), n'a aucune plage : rien ne change pour lui.

Semaine d'une plage : celle de la séance si elle est en semaine A ou B alors que le cours de premier
niveau est hebdomadaire (mode 2, par exemple) ; sinon "" — la semaine du cours, choisie par le
calcul pour un cours en quinzaine (ses séances la suivent à l'écriture du résultat).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from sqlalchemy.orm import Session

from backend.app.modules.timetable_solver.models.sites_collection import _course_all_divisions, _leaf_courses


@dataclass
class TeacherSegmentData:
    """Plage d'un enseignant dans un cours de premier niveau, relative à son début."""
    teacher_id: int
    offset_minutes: int
    duration_minutes: int
    week_type: str = ""


@dataclass
class AudienceSegmentData:
    """
    Plage d'une séance et de son public, relative au début du cours de premier niveau.
    `division_ids` : toutes les classes touchées (directes, par les parties et par les groupes) ;
    `direct_division_ids` : les classes entières ; `class_part_ids` : les parties de classe, avec
    celles des groupes et toutes celles des classes entières — même calcul que
    `CourseData.class_part_ids` (course_placement_common.py), pour que les profils d'élèves s'y
    reconnaissent de la même façon.
    """
    offset_minutes: int
    duration_minutes: int
    week_type: str = ""
    division_ids: List[int] = field(default_factory=list)
    direct_division_ids: List[int] = field(default_factory=list)
    class_part_ids: List[int] = field(default_factory=list)


@dataclass
class OccupancyData:
    teacher_segments_by_course: Dict[int, List[TeacherSegmentData]] = field(default_factory=dict)
    audience_segments_by_course: Dict[int, List[AudienceSegmentData]] = field(default_factory=dict)


def _week(value) -> str:
    return getattr(value, "value", value) or "W"


def _class_part_ids(course) -> List[int]:
    parts = {cp.id for cp in course.class_parts}
    for group in course.groups:
        parts.update(cp.id for cp in group.class_parts)
    for division in course.divisions:
        for partition in division.partitions:
            parts.update(cp.id for cp in partition.class_parts)
    return sorted(parts)


def gather_occupancy_data(db: Session, top_courses: list) -> OccupancyData:
    """`top_courses` : les cours de premier niveau (ORM) que le moteur place."""
    from backend.app.modules.timetable_base.models.system_settings import standard_timeslot_duration

    step = standard_timeslot_duration(db)
    data = OccupancyData()
    for top in top_courses:
        leaves = [(leaf, offset) for leaf, offset in _leaf_courses(top) if leaf is not top]
        if not leaves:
            continue
        top_week = _week(top.week_type)

        def week_of(leaf) -> str:
            leaf_week = _week(leaf.week_type)
            return leaf_week if top_week == "W" and leaf_week in ("A", "B") else ""

        whole = all(
            offset == 0 and leaf.duration_minutes == top.duration_minutes and week_of(leaf) == ""
            for leaf, offset in leaves
        )
        if whole:
            continue
        data.teacher_segments_by_course[top.id] = [
            TeacherSegmentData(teacher_id=teacher.id, offset_minutes=offset * step,
                               duration_minutes=leaf.duration_minutes, week_type=week_of(leaf))
            for teacher in top.teachers
            for leaf, offset in leaves
            if teacher in leaf.teachers
        ]
        data.audience_segments_by_course[top.id] = [
            AudienceSegmentData(
                offset_minutes=offset * step, duration_minutes=leaf.duration_minutes, week_type=week_of(leaf),
                division_ids=sorted(_course_all_divisions(leaf)),
                direct_division_ids=sorted(d.id for d in leaf.divisions),
                class_part_ids=_class_part_ids(leaf),
            )
            for leaf, offset in leaves
            if leaf.divisions or leaf.class_parts or leaf.groups
        ]
    return data
