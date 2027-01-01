"""
Mesures de l'emploi du temps EN BASE pour le tableau de bord (architecture.md § 28.Q, spec.md
« Tableau de bord ») : deux ressources virtuelles, lues par l'API générique comme `TrmdLine`.

- `TimetableQualityLine` (`timetable_quality_lines`) : une ligne par enseignant qui a au moins un
  cours, et une par PROFIL d'élèves (une classe et un ensemble de parties de classe, partagés par
  plusieurs élèves, qui ont donc le même emploi du temps), avec ses minutes de trou hebdomadaire.
  Toutes les lignes sont produites, y compris celles à zéro trou : la moyenne du tableau de bord
  porte sur toute la population (somme des `student_count` = nombre d'élèves).
- `PlacementIssueLine` (`placement_issues`) : une ligne par cours placé qui enfreint au moins une
  règle stricte, avec les règles en cause.

Le calcul est fait par le cœur Rust du solveur (`klepsydrix_solver_core::course_placement::quality`,
via `klepsydrix_solver_py`), sur le problème de placement collecté comme pour le score détaillé
(`course_placement_adapter._build_course_placement_problem`) : un trou a la définition même des
contraintes `Teacher/Division gap minimization`. Toujours SolverForge, côté serveur, quel que soit
`timetable_solver.engine` : c'est une mesure, pas une résolution.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from sqlalchemy.orm import Session

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import TransientModel


def _slice(rows: list, domain: Optional[dict], limit: Optional[int], offset: Optional[int]) -> list:
    """Filtre simple (égalité, liste = IN) puis pagination, comme l'API générique les transmet."""
    for key, value in (domain or {}).items():
        wanted = value if isinstance(value, list) else [value]
        rows = [row for row in rows if getattr(row, key, None) in wanted]
    start = offset or 0
    return rows[start:start + limit] if limit else rows[start:]


def student_profiles(db: Session) -> list[dict]:
    """
    Profils d'élèves : les élèves qui ont la même classe, les mêmes parties de classe (liens en
    cours, `Student.class_parts`) et les mêmes aménagements actifs aujourd'hui (spec.md, « Élèves
    détachés et aménagements d'emploi du temps ») ont le même emploi du temps. Un profil par
    combinaison distincte, avec son effectif — quelques centaines au plus, même pour un grand lycée.

    Les aménagements sont ramenés aux cours de PREMIER NIVEAU, les seuls que le moteur connaît :
    un élève détaché dans un cours enfant suit son cours parent ; un cours non suivi n'est retiré
    que s'il est lui-même de premier niveau (le retrait d'un enfant ne vide pas son parent).
    """
    from datetime import date

    # Un élève sans classe (pré-rentrée, spec.md §6ter) n'a pas encore d'emploi du temps : il
    # n'entre dans aucun profil, ni donc dans les moyennes du tableau de bord.
    # Parties de classe de tous les élèves en une requête (audit d'architecture, BACK-1 point 2) :
    # une par élève sinon, à chaque score et chaque lecture du problème en mode « par élèves ».
    from sqlalchemy.orm import selectinload

    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustmentMode
    from backend.app.modules.timetable_base.models.student_timetable import active_adjustments
    students = db.query(Student).filter(Student.division_id.isnot(None)).options(
        selectinload(Student.class_parts), selectinload(Student.division)).all()
    lines_by_student = active_adjustments(db, [s.id for s in students], date.today())
    parent_of = dict(db.query(Course.id, Course.parent_id).tuples().all())

    def top_level(course_id: int) -> int:
        seen = set()
        while (parent_id := parent_of.get(course_id)) is not None and course_id not in seen:
            seen.add(course_id)
            course_id = parent_id
        return course_id

    profiles: dict[tuple, dict] = {}
    for student in students:
        parts = sorted(student.class_parts, key=lambda cp: cp.id)
        lines = lines_by_student.get(student.id, [])
        added = sorted({top_level(l.course_id) for l in lines if l.mode == StudentCourseAdjustmentMode.DETACHED})
        removed = sorted({l.course_id for l in lines if l.mode == StudentCourseAdjustmentMode.NOT_FOLLOWED and parent_of.get(l.course_id) is None})
        key = (student.division_id, tuple(cp.id for cp in parts), tuple(added), tuple(removed))
        profile = profiles.get(key)
        if profile is None:
            division_name = student.division.name if student.division else "?"
            name = f"{division_name} — {', '.join(cp.name for cp in parts)}" if parts else division_name
            profile = profiles[key] = {
                "id": len(profiles) + 1, "division_id": student.division_id,
                "class_part_ids": [cp.id for cp in parts], "added_course_ids": added, "removed_course_ids": removed,
                "name": name, "student_count": 0, "adjusted_students": [], "student_ids": [],
            }
        profile["student_count"] += 1
        # Élèves du profil : la demi-pension en mode « par élèves » y compte ses demi-pensionnaires
        # (half_board_collection.py, spec.md BR-006).
        profile["student_ids"].append(student.id)
        if added or removed:
            profile["adjusted_students"].append(student.display_name)
    for profile in profiles.values():
        if profile["adjusted_students"]:
            profile["name"] += " — " + _("aménagé : {names}", names=", ".join(profile["adjusted_students"][:3]))
    return sorted(profiles.values(), key=lambda p: p["id"])


def _problem_kwargs(problem) -> dict:
    return dict(
        preferences=problem.preferences, class_part_links=problem.class_part_links,
        teacher_ids=problem.teacher_ids, resource_constraints=problem.resource_constraints,
        divisions=problem.divisions, course_to_course_constraints=problem.course_to_course_constraints,
        group_demands=problem.group_demands, half_board=problem.half_board, sites=problem.sites, occupancy=problem.occupancy,
    )


def _tolerance_minutes(hours) -> Optional[int]:
    return None if hours is None else int(round(hours * 60))


class TimetableQualityLine(TransientModel):
    __tablename__ = "timetable_quality_lines"

    _fields = [
        "id", "resource_type", "name", "teacher_id", "division_id", "student_count",
        "gap_minutes", "tolerance_minutes", "over_tolerance",
    ]
    _field_info = {
        "resource_type": {"label": N_("Type"), "type": "select", "readOnly": True, "options": [
            {"value": "student_profile", "label": N_("Élèves")}, {"value": "teacher", "label": N_("Enseignant")},
        ]},
        "name": {"label": N_("Nom"), "type": "text", "readOnly": True},
        "teacher_id": {"label": N_("Enseignant"), "resource": "teachers", "type": "select", "readOnly": True, "widget": "many2one_avatar"},
        "division_id": {"label": N_("Classe"), "resource": "divisions", "type": "select", "readOnly": True},
        # Nombre de personnes de la ligne : élèves du profil, 1 pour un enseignant. Sert aussi de
        # poids à la moyenne de la tuile de statistiques, d'où un libellé neutre.
        "student_count": {"label": N_("Effectif"), "type": "number", "readOnly": True},
        "gap_minutes": {"label": N_("Trous hebdomadaires"), "type": "duration", "readOnly": True},
        "tolerance_minutes": {"label": N_("Tolérance"), "type": "duration", "readOnly": True},
        "over_tolerance": {"label": N_("Au-delà de la tolérance"), "type": "boolean", "readOnly": True},
    }

    def __init__(self, **values):
        for name in self._fields:
            setattr(self, name, values.get(name))

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        from klepsydrix_solver_py import course_placement_quality

        if TYPE_CHECKING:
            # Vus avec ce que timetable_base leur ajoute (core/modules/extension.py, « Typage »).
            from backend.app.modules.timetable_base.models.division import DivisionTimetable as Division
            from backend.app.modules.timetable_base.models.teacher import TeacherTimetable as Teacher
        else:
            from backend.app.modules.base_school.models.division import Division
            from backend.app.modules.base_school.models.teacher import Teacher
        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            _build_course_placement_problem,
        )

        problem = _build_course_placement_problem(db)
        profiles = student_profiles(db)
        teacher_gaps, profile_gaps = course_placement_quality(
            problem.timeslots, problem.courses,
            [(p["id"], p["division_id"], p["class_part_ids"], p["added_course_ids"], p["removed_course_ids"]) for p in profiles],
            **_problem_kwargs(problem),
        )
        rows: list = []
        gap_by_profile = dict(profile_gaps)
        divisions = {d.id: d for d in db.query(Division).all()}
        for profile in profiles:
            division = divisions.get(profile["division_id"])
            tolerance = _tolerance_minutes(division.max_gap_hours_per_week if division else None)
            gap = gap_by_profile.get(profile["id"], 0)
            rows.append(cls(
                id=len(rows) + 1, resource_type="student_profile", name=profile["name"],
                division_id=profile["division_id"], student_count=profile["student_count"], gap_minutes=gap,
                tolerance_minutes=tolerance, over_tolerance=tolerance is not None and gap > tolerance,
            ))
        teachers = {t.id: t for t in db.query(Teacher).filter(Teacher.id.in_([tid for tid, _ in teacher_gaps])).all()} if teacher_gaps else {}
        for teacher_id, gap in teacher_gaps:
            teacher = teachers.get(teacher_id)
            tolerance = _tolerance_minutes(teacher.max_gap_hours_per_week if teacher else None)
            rows.append(cls(
                id=len(rows) + 1, resource_type="teacher", name=teacher.display_name if teacher else str(teacher_id),
                teacher_id=teacher_id, student_count=1, gap_minutes=gap,
                tolerance_minutes=tolerance, over_tolerance=tolerance is not None and gap > tolerance,
            ))
        rows.sort(key=lambda row: (-row.gap_minutes, row.resource_type, row.name or ""))
        for index, row in enumerate(rows, start=1):
            row.id = index
        return _slice(rows, domain, limit, offset)


# Libellés des règles strictes les plus courantes ; une autre garde son nom de contrainte (le même
# que celui du score détaillé et des alertes de la grille).
HARD_CONSTRAINT_LABELS = {
    "Teacher conflict": N_("Conflit d'enseignant"),
    "Division conflict": N_("Conflit de classe"),
    "Group link conflict": N_("Conflit entre groupes d'élèves"),
    "Class part conflict": N_("Conflit de partie de classe"),
    "Non-teaching staff conflict": N_("Conflit de personnel"),
    "Detached student conflict": N_("Conflit d'élève détaché"),
    "Leaf classroom conflict": N_("Salle réservée deux fois"),
    "Leaf classroom unsuited": N_("Salle inadaptée"),
    "Classroom group capacity": N_("Pas assez de salles du type demandé"),
    "Resource unavailability (strict)": N_("Indisponibilité stricte"),
    "Course break overlap": N_("Chevauche une récréation"),
    "Course day overflow": N_("Déborde de la journée"),
    "Division half board": N_("Demi-pension : aucun service libre (classe)"),
    "Teacher half board": N_("Demi-pension : aucun service libre (enseignant)"),
    "Half board capacity": N_("Demi-pension : élèves sans place au réfectoire"),
    "Site travel time": N_("Sites : temps de trajet insuffisant"),
    "Site change moment": N_("Sites : changement de site hors pause"),
    "Site max changes": N_("Sites : trop de changements de site"),
}


def _describe_course(course) -> str:
    """« Maths — 6A, 6A-LV2 — Lundi 08h00 » : un cours n'a pas de libellé parlant par lui-même."""
    if course is None:
        return ""
    subject = course.subject_relation.short_name if getattr(course, "subject_relation", None) else "?"
    audience = [d.code for d in course.divisions] + [g.name for g in course.groups] + [cp.name for cp in course.class_parts]
    slot = course.timeslot.display_name if course.timeslot else ""
    return " — ".join(part for part in (subject, ", ".join(audience), slot) if part)


class PlacementIssueLine(TransientModel):
    __tablename__ = "placement_issues"

    _fields = ["id", "course_id", "description", "rules", "constraint_names"]
    _field_info = {
        "course_id": {"label": N_("Cours"), "resource": "courses", "type": "select", "readOnly": True},
        "description": {"label": N_("Matière, public, créneau"), "type": "text", "readOnly": True},
        "rules": {"label": N_("Règles enfreintes"), "type": "text", "readOnly": True},
        "constraint_names": {"label": N_("Contraintes"), "type": "text", "readOnly": True, "hidden": True},
    }

    def __init__(self, **values):
        for name in self._fields:
            setattr(self, name, values.get(name))

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        from klepsydrix_solver_py import course_placement_issues

        from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
            _build_course_placement_problem,
        )

        problem = _build_course_placement_problem(db)
        issues = course_placement_issues(problem.timeslots, problem.courses, **_problem_kwargs(problem))
        from backend.app.modules.timetable_base.models.course import Course

        courses = {c.id: c for c in db.query(Course).filter(Course.id.in_([cid for cid, _c in issues])).all()} if issues else {}
        rows: list = []
        for course_id, constraints in sorted(issues):
            names = [name for name, _impact in constraints]
            rows.append(cls(
                id=len(rows) + 1, course_id=course_id, description=_describe_course(courses.get(course_id)),
                rules=", ".join(_(HARD_CONSTRAINT_LABELS[name]) if name in HARD_CONSTRAINT_LABELS else name for name in names),
                constraint_names="|".join(names),
            ))
        return _slice(rows, domain, limit, offset)
