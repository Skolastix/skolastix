"""
Accompagnants (AESH) dans l'emploi du temps (spec.md, « Élèves détachés et aménagements d'emploi
du temps », § « Accompagnants (AESH) ») — calculs partagés par l'action « Affecter les accompagnants
aux cours » (projet d'accompagnement), le suivi des heures et la liste des cours sans accompagnant
(fiche de l'élève).

Un AESH est une ressource comme une autre (personnel non enseignant du cours) : on ne l'affecte
jamais en force. Sont laissés de côté, et signalés :
- les cours que l'élève ne suit que partiellement (l'AESH, affecté au cours entier, serait aussi
  dans le cours où l'élève est détaché, sur la plage commune) ;
- les cours où l'AESH est déjà pris au même moment, ou indisponible (vœu rouge).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy.orm import Session

from backend.app.core.i18n import _, format_time
from backend.app.modules.timetable_base.models.student_timetable import (
    ALL_WEEKS,
    KIND_STRUCTURE,
    course_slot,
    effective_roster,
    effective_timetable,
    effective_timetables,
)

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.timetable_base.models.course import Course


def active_staff_links(project, on_date: date) -> list:
    return [link for link in project.staff_links if link.is_active_on(on_date)]


def slot_label(course) -> str:
    from backend.app.modules.timetable_base.models.time_utils import day_of_week_label

    slot = course_slot(course)
    if slot is None:
        return _("non placé")
    label = f"{day_of_week_label(slot.day_of_week)} {format_time(slot.start)} – {format_time(slot.end)}"
    if slot.weeks != ALL_WEEKS:
        label += " " + _("(semaine {value})", value=next(iter(slot.weeks)))
    return label


def staff_busy(db: Session, staff_id: int, course) -> Optional[Course]:
    """Cours qui occupe déjà cet accompagnant pendant `course` (même chevauchement que le contrôle
    des ressources, Course._conflict_query_builder), ou None."""
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.timetable_base.models.course import Course

    get_conflict_query = course.placed_conflict_query(db)
    if get_conflict_query is None:
        return None
    return get_conflict_query(Course.non_teaching_staffs.any(NonTeachingStaff.id == staff_id)).first()


def staff_unavailable(db: Session, staff_id: int, course) -> bool:
    """Un vœu rouge (indisponible) de l'accompagnant tombe-t-il pendant `course` ?"""
    from backend.app.modules.timetable_base.models.preference import ResourcePreference
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    slot = course_slot(course)
    if slot is None:
        return False
    prefs = (
        db.query(ResourcePreference).join(Timeslot, Timeslot.id == ResourcePreference.timeslot_id)
        .filter(
            ResourcePreference.resource_type == "NonTeachingStaff",
            ResourcePreference.resource_id == staff_id,
            Timeslot.day_of_week == slot.day_of_week,
            Timeslot.minutes_from_midnight >= slot.start,
            Timeslot.minutes_from_midnight < slot.end,
        ).all()
    )
    for pref in prefs:
        level = getattr(pref.preference_level, "value", pref.preference_level)
        week = getattr(pref.week_type, "value", pref.week_type)
        if level == "Unsuited" and (week == "W" or week in slot.weeks):
            return True
    return False


def _followed_courses(db: Session, student, on_date: date) -> tuple[dict, set]:
    """Cours suivis (par id) et ids des cours suivis seulement en partie."""
    courses, partial = {}, set()
    for fragment in effective_timetable(db, student, on_date):
        courses[fragment.course.id] = fragment.course
        if fragment.kind == KIND_STRUCTURE and fragment.partial:
            partial.add(fragment.course.id)
    return courses, partial


def _staff_ids(course) -> set:
    return {s.id for s in course.non_teaching_staffs}


# --- Suivi des heures -----------------------------------------------------------------------


@dataclass
class AccompanimentHours:
    course_minutes: int = 0
    accompanied_minutes: int = 0
    unaccompanied_course_ids: list = field(default_factory=list)


def accompaniment_hours_batch(db: Session, projects: list, on_date: Optional[date] = None) -> list[AccompanimentHours]:
    """
    Pour chaque projet (dans l'ordre reçu) : heures hebdomadaires de l'élève (moyenne des semaines
    A et B : un cours d'une semaine sur deux compte pour moitié), part accompagnée (au moins un
    accompagnant actif du projet affecté au cours) et cours sans accompagnant. Un projet sans
    accompagnant actif vaut zéro partout.

    Calculé EN LOT (méthode par lot des champs du projet et leur recherche, décision n° 20 du suivi
    de l'audit) : accompagnants des projets en une requête, emplois du temps de tous les élèves
    concernés en quelques-unes (`effective_timetables`), personnels de tous les cours en une —
    jamais un calcul par projet avec ses requêtes.
    """
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.orm import selectinload

    from backend.app.modules.base_school.models.student import StudentAccompanimentProject
    from backend.app.modules.timetable_base.models.course import Course

    on_date = on_date or date.today()
    saved = [project for project in projects if getattr(project, "id", None) is not None]
    if len(saved) > 1:
        # Accompagnants (et leur projet, pour leurs dates effectives) et élèves de tous les projets.
        db.query(StudentAccompanimentProject).filter(StudentAccompanimentProject.id.in_(sorted(p.id for p in saved))).options(
            selectinload(StudentAccompanimentProject.staff_links), selectinload(StudentAccompanimentProject.student),
        ).all()
    staff_by_project = [{link.non_teaching_staff_id for link in active_staff_links(project, on_date)} for project in projects]
    students = list({project.student.id: project.student for project, staff in zip(projects, staff_by_project)
                     if staff and project.student is not None}.values())
    timetables = effective_timetables(db, students, on_date, course_options=(selectinload(Course.non_teaching_staffs),))
    unloaded = sorted({fragment.course.id for fragments in timetables.values() for fragment in fragments
                       if "non_teaching_staffs" in sa_inspect(fragment.course).unloaded})
    if len(unloaded) > 1:
        # Personnels des cours pas encore chargés (cours où l'élève est détaché ; tous, pour un seul
        # élève) : une requête plutôt qu'une par cours.
        db.query(Course).filter(Course.id.in_(unloaded)).options(selectinload(Course.non_teaching_staffs)).all()

    result = []
    for project, staff in zip(projects, staff_by_project):
        if not staff or project.student is None:
            result.append(AccompanimentHours())
            continue
        hours = AccompanimentHours()
        course_minutes = accompanied_minutes = 0.0
        unaccompanied: list = []
        for fragment in timetables.get(project.student.id, []):
            minutes = (fragment.end - fragment.start) * len(fragment.weeks) / 2
            course_minutes += minutes
            if staff & _staff_ids(fragment.course):
                accompanied_minutes += minutes
            elif fragment.course.id not in unaccompanied:
                unaccompanied.append(fragment.course.id)
        hours.course_minutes = int(round(course_minutes))
        hours.accompanied_minutes = int(round(accompanied_minutes))
        hours.unaccompanied_course_ids = unaccompanied
        result.append(hours)
    return result


def accompaniment_hours(db: Session, project, on_date: Optional[date] = None) -> AccompanimentHours:
    """Heures d'un seul projet : `accompaniment_hours_batch` pour ce projet."""
    return accompaniment_hours_batch(db, [project], on_date)[0]


# --- Action « Affecter les accompagnants aux cours » ----------------------------------------


def accompaniment_plan(db: Session, project, on_date: Optional[date] = None) -> dict:
    """
    Ce que l'action ferait, sans rien écrire : `additions` (accompagnant à ajouter à un cours),
    `skipped` (cours laissés de côté, avec la raison), `removals` (cours où un accompagnant figure
    alors qu'aucun des élèves qu'il accompagne ne le suit plus — proposés, jamais automatiques).
    """
    from backend.app.modules.base_school.models.student import StudentAccompanimentStaffLink

    on_date = on_date or date.today()
    links = active_staff_links(project, on_date)
    additions: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    removals: list[dict[str, Any]] = []
    if not links or project.student is None:
        return {"additions": additions, "skipped": skipped, "removals": removals}
    courses, partial = _followed_courses(db, project.student, on_date)
    for link in links:
        staff = link.non_teaching_staff
        for course in courses.values():
            if staff.id in _staff_ids(course):
                continue
            reason = None
            if course.id in partial:
                reason = _("suivi en partie seulement")
            else:
                busy = staff_busy(db, staff.id, course)
                if busy is not None:
                    reason = _("{name} déjà dans {course}", name=staff.display_name, course=busy.display_name)
                elif staff_unavailable(db, staff.id, course):
                    reason = _("{name} indisponible", name=staff.display_name)
            entry = {"course": course, "staff": staff}
            if reason:
                skipped.append({**entry, "reason": reason})
            else:
                additions.append(entry)

        # Retraits : les élèves que cet accompagnant accompagne aujourd'hui, tous projets confondus.
        accompanied_student_ids = {
            other.project.student_id
            for other in db.query(StudentAccompanimentStaffLink).filter(StudentAccompanimentStaffLink.non_teaching_staff_id == staff.id).all()
            if other.project is not None and other.is_active_on(on_date)
        }
        for course in staff.courses:
            if course.is_composed:
                continue
            followers = {student.id for student, _mention in effective_roster(db, course, on_date)}
            if not followers & accompanied_student_ids:
                removals.append({"course": course, "staff": staff})
    return {"additions": additions, "skipped": skipped, "removals": removals}


def plan_rows(entries: list, apply_default: bool) -> list:
    return [
        {
            "id": index + 1,
            "course_id": entry["course"].id,
            "staff_id": entry["staff"].id,
            "course_label": entry["course"].display_name,
            "slot_label": slot_label(entry["course"]),
            "staff_label": entry["staff"].display_name,
            "reason": entry.get("reason"),
            "apply": apply_default,
        }
        for index, entry in enumerate(entries)
    ]


def assign_staff(db: Session, course, staff_id: int) -> None:
    ids = sorted(_staff_ids(course) | {staff_id})
    course.update(db, {"non_teaching_staff_ids": ids})


def unassign_staff(db: Session, course, staff_id: int) -> None:
    ids = sorted(_staff_ids(course) - {staff_id})
    course.update(db, {"non_teaching_staff_ids": ids})


# --- Cours sans accompagnant (fiche de l'élève) ---------------------------------------------


def unaccompanied_rows(db: Session, student, on_date: Optional[date] = None) -> list:
    """
    Pour chaque cours que l'élève suit sans aucun de ses accompagnants actifs : une ligne par
    accompagnant disponible à ce moment-là (ni dans un autre cours, ni indisponible) — d'abord ceux
    de l'élève, puis les autres accompagnants de l'établissement (personnels liés à au moins un
    projet actif), pour un remplacement.
    """
    from backend.app.modules.base_school.models.student import StudentAccompanimentStaffLink

    on_date = on_date or date.today()
    own_staff = {}
    for project in student.accompaniment_projects:
        for link in active_staff_links(project, on_date):
            own_staff[link.non_teaching_staff_id] = link.non_teaching_staff
    if not own_staff:
        return []
    others = {}
    for link in db.query(StudentAccompanimentStaffLink).all():
        if link.non_teaching_staff_id not in own_staff and link.is_active_on(on_date):
            others[link.non_teaching_staff_id] = link.non_teaching_staff

    rows: list[dict[str, Any]] = []
    courses, partial = _followed_courses(db, student, on_date)
    for course in courses.values():
        if course_slot(course) is None or set(own_staff) & _staff_ids(course):
            continue
        for origin, pool in ((_("de l'élève"), own_staff), (_("autre accompagnant"), others)):
            for staff in sorted(pool.values(), key=lambda s: s.display_name):
                if staff_busy(db, staff.id, course) is not None or staff_unavailable(db, staff.id, course):
                    continue
                rows.append({
                    "id": len(rows) + 1,
                    "course_id": course.id,
                    "staff_id": staff.id,
                    "course_label": course.display_name + (" — " + _("partiel") if course.id in partial else ""),
                    "slot_label": slot_label(course),
                    "staff_label": staff.display_name,
                    "origin": origin,
                })
    return rows
