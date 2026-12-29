from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import select
from typing import Dict, Any, Optional

from backend.app.core.database import get_db
from backend.app.core import db_registry
from backend.app.core.api.generic import sqla_to_dict
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_base.models.course import Course, PlacementConflictError
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
from backend.app.modules.base_school.models.group import Group
from backend.app.modules.timetable_base.models.constraint import ResourceConstraint, SubjectToSubjectConstraint
from backend.app.core.i18n import _

router = APIRouter(prefix="/api/timetable")


def _require_course_access(db: Session, operation: str):
    """
    Ces routes ne passent pas par le CRUD générique (score/heatmap/simulate calculent des données
    dérivées, solve/stop pilotent un thread, reset/simulate/apply-change interrogent Course
    directement plutôt que via Course.read()) — donc aucune protection automatique du moteur de
    droits (voir base.py::CRUDMixin) ne s'applique ici. Vérification explicite, portant sur le
    MODÈLE Course : ces routes agissent sur TOUS les cours à la fois, jamais sur un cours précis.

    D'où un traitement dissymétrique entre lecture et écriture (voir architecture.md §18.F) :
    - **lecture** (score, heatmap, simulate-change) : le droit `perm_read` suffit. Un domaine
      restrictif n'est pas appliqué — ces routes renvoient des agrégats calculés sur l'ensemble
      des cours, limite assumée et documentée ;
    - **écriture** (stop, reset, apply-change) : le droit
      `perm_write` ne suffit PAS s'il est assorti d'un domaine. Un domaine signifie « vous
      pouvez écrire sur CE sous-ensemble » ; or ces routes ne savent pas se restreindre à un
      sous-ensemble. Les laisser passer reviendrait à écrire sur des cours hors du domaine —
      exactement ce que le domaine interdit. Refus, plutôt qu'une écriture qui déborde.

    **Fail-closed sur le drapeau absent**, contrairement au reste du moteur de droits (base.py,
    generic.py::_check_rpc_access) qui traite son absence comme un mode système légitime. La
    différence tient au point d'appel : ces fonctions-là sont aussi traversées par du code interne
    (seed, cascades, `@constrains`, solveur), qui doit voir toutes les données ; `_require_course_
    access` n'est appelée QUE depuis des routes HTTP, où `current_db_user` a nécessairement déjà
    posé le drapeau (dépendance de routeur, garantie au démarrage par `core/route_guard.py`). Un
    drapeau absent ici ne peut donc signaler qu'un câblage cassé — cas où laisser passer une
    résolution ou une remise à zéro sur l'intégralité des cours serait le pire des comportements.
    """
    user_id = getattr(db, "skolastix_user_id", None)
    if user_id is None:
        raise RuntimeError(
            "_require_course_access appelée sans db.skolastix_user_id : cette fonction n'est "
            "appelée que depuis des routes HTTP, où current_db_user pose toujours le drapeau. "
            "Son absence signale un câblage de routage cassé, pas un mode système légitime."
        )
    from backend.app.core.access_control import access_domain_clause, current_user
    user = current_user(db)
    has_access, clause = access_domain_clause(db, Course, user, operation)
    if not has_access:
        raise HTTPException(status_code=403, detail=_("Droit « {operation} » refusé sur courses.", operation=operation))
    # clause None = droit total (au moins une ligne ir_model_access sans domaine) ; non-None =
    # restreint à un sous-ensemble, incompatible avec une action globale.
    if operation != "read" and clause is not None:
        raise HTTPException(
            status_code=403,
            detail=_("Cette action porte sur l'ensemble des cours, or votre droit d'écriture est "
                   "restreint à une partie d'entre eux."),
        )

# GET "" (collation teachers/classrooms/divisions/timeslots/courses/non_teaching_staffs en un
# round-trip) a été retiré : le frontend appelle désormais directement l'API générique pour
# chacune de ces ressources (voir App.vue::loadData, architecture.md §15.U) — même filtre
# school_id, mêmes données (en mieux : sqla_to_dict() sérialise plus de champs que les dicts à la
# main que cet endpoint construisait ici). Le seul filtre non trivial (timeslots "actifs") est
# désormais une hybrid_property générique (Timeslot.active, voir timeslot.py) plutôt qu'une
# logique bespoke à cet endpoint.

# État du calcul, score, aide au placement (heatmap) et arrêt : routes du module timetable_solver
# (modules/timetable_solver/timetable_routes.py), mêmes adresses.

@router.post("/reset")
def reset(db: Session = Depends(get_db)):
    _require_course_access(db, "write")
    courses = db.execute(select(Course)).scalars().unique().all()
    for c in courses:
        c.update(db, {
            "timeslot_id": None,
            "is_pinned": False
        })
    return {"status": "success"}


from pydantic import BaseModel

# Endpoint 4a/4b (« Optimiser l'emploi du temps », plan salles §4/§5) : pas de route REST ici —
# porté par WizardOptimizeTimetable (backend/app/models/wizard_optimize_timetable.py, TransientModel
# singleton) + GenericWizard.vue via l'appel de méthode d'instance générique existant
# (/api/generic/wizard_optimize_timetables/1/call/rpc_start_optimize), même mécanisme que
# WizardCourseGeneration pour « Générer les cours » — pas de nouvelle route ni de nouveau widget.


class CourseUpdate(BaseModel):
    timeslot_id: Optional[int] = None
    is_pinned: Optional[bool] = None
    # Collection possédée (commandes façon Odoo, voir CRUDMixin._apply_owned_collection_commands)
    # : id nu à conserver, ou {"classroom_id": X, "quantity": N} à créer — pas une simple liste
    # d'ids de salle depuis le retrait de course_classrooms (M2M) au profit de
    # CourseClassroomRequirement (quantity).
    classroom_requirement_ids: Optional[list] = None
    week_type: Optional[str] = None
    # Durée changée à la souris sur la grille (bords haut et bas du cours, spec.md « Allonger ou
    # raccourcir un cours ») : avec timeslot_id pour le bord haut, seule pour le bord bas.
    duration_minutes: Optional[int] = None

@router.put("/courses/{course_id}")
def update_course(course_id: int, payload: CourseUpdate, db: Session = Depends(get_db)):
    # Course.read() (pas db.get()) : applique le filtre de lecture du moteur de droits — un cours
    # hors du domaine de l'utilisateur doit rester invisible (404), pas juste refuser l'écriture
    # après avoir déjà révélé son existence/état via la sérialisation plus bas.
    items = Course.read(db, domain={"id": course_id})
    course = items[0] if items else None
    if not course:
        raise HTTPException(status_code=404, detail=_("Cours non trouvé"))
    
    vals = payload.model_dump(exclude_unset=True)
    if vals:
        try:
            course.update(db, vals)
        except PlacementConflictError as e:
            return _conflict_response(e)
        except ValueError as e:
            raise HTTPException(status_code=409, detail=str(e))
        
    modified_courses = [course] + list(course.children)

    # sqla_to_dict (le sérialiseur du CRUD générique), et non une projection maison : App.vue
    # REMPLACE l'objet cours du store par celui renvoyé ici (voir onUnassignCourse/onDropCourse/
    # onTogglePinCourse), donc toute clé absente de cette réponse est perdue côté client alors
    # qu'elle était présente au chargement initial (fetchAllGenericItems('courses')). L'ancienne
    # projection omettait notamment subject_id — devenu la seule source de vérité pour la matière
    # et la couleur (voir CourseCard.vue) —, d'où un cours qui perdait sa matière en revenant
    # dans la liste des cours à placer. Une seule sérialisation partagée = plus de divergence
    # possible à chaque nouveau champ du modèle.
    serialized_courses = [sqla_to_dict(c) for c in modified_courses]

    return {"status": "success", "courses": serialized_courses}


def _readable_course(db: Session, course_id: int) -> Course:
    """Cours lu avec le filtre de lecture du moteur de droits (404 s'il est hors de portée)."""
    items = Course.read(db, domain={"id": course_id})
    if not items:
        raise HTTPException(status_code=404, detail=_("Cours non trouvé"))
    return items[0]


def _conflict_response(error: PlacementConflictError) -> JSONResponse:
    """Réponse 409 d'un placement refusé pour chevauchement : le message du premier conflit
    (`detail`, comme toute erreur) et la liste de tous les cours gênants (`conflicts`), pour la
    fenêtre de conflit de la grille (spec.md, « Déposer un cours sur un créneau occupé »)."""
    return JSONResponse(status_code=409, content={"detail": str(error), "conflicts": error.conflicts})


def _serialized_with_children(courses) -> list:
    seen, result = set(), []
    for course in courses:
        for item in [course, *course.children]:
            if item.id not in seen:
                seen.add(item.id)
                result.append(sqla_to_dict(item))
    return result


class PlaceDisplacingPayload(BaseModel):
    timeslot_id: int
    week_type: Optional[str] = None
    duration_minutes: Optional[int] = None
    displace_ids: list[int]


@router.post("/courses/{course_id}/place-displacing")
def place_displacing(course_id: int, payload: PlaceDisplacingPayload, db: Session = Depends(get_db)):
    """
    Retire de la grille les cours qui gênent, puis place celui-ci, en une seule transaction (tout
    ou rien : jamais d'état intermédiaire enregistré). Un cours épinglé n'est jamais retiré. S'il
    reste un conflit, rien n'est enregistré et la réponse 409 liste les cours qui gênent encore.
    """
    course = _readable_course(db, course_id)
    displaced = [_readable_course(db, other_id) for other_id in dict.fromkeys(payload.displace_ids) if other_id != course_id]
    pinned = [other.display_name for other in displaced if other.is_pinned]
    if pinned:
        raise ValueError(_("Impossible de retirer un cours épinglé : déverrouillez-le d'abord ({names}).", names=", ".join(pinned)))
    vals = {"timeslot_id": payload.timeslot_id}
    if payload.week_type:
        vals["week_type"] = payload.week_type
    if payload.duration_minutes:
        vals["duration_minutes"] = payload.duration_minutes
    try:
        for other in displaced:
            other.update(db, {"timeslot_id": None})
        course.update(db, vals)
    except PlacementConflictError as e:
        db.rollback()
        return _conflict_response(e)
    return {"status": "success", "courses": _serialized_with_children([course, *displaced])}


class SwapPayload(BaseModel):
    other_id: int
    timeslot_id: int
    week_type: Optional[str] = None


@router.post("/courses/{course_id}/swap")
def swap_courses(course_id: int, payload: SwapPayload, db: Session = Depends(get_db)):
    """
    Échange deux cours, en une seule transaction : celui-ci prend la place visée (créneau et, pour
    un cours non hebdomadaire, semaine), le cours qui l'occupait prend l'ancienne place de celui-ci
    (créneau et semaine), ou retourne parmi les cours à placer si celui-ci n'était pas placé.
    Rien n'est enregistré si l'un des deux placements est impossible.
    """
    course = _readable_course(db, course_id)
    other = _readable_course(db, payload.other_id)
    if course.is_pinned or other.is_pinned:
        raise ValueError(_("Impossible d'échanger un cours épinglé : déverrouillez-le d'abord."))
    old_timeslot_id = course.timeslot_id
    old_week = getattr(course.week_type, "value", course.week_type)
    other_week = getattr(other.week_type, "value", other.week_type)
    vals = {"timeslot_id": payload.timeslot_id}
    if payload.week_type:
        vals["week_type"] = payload.week_type
    other_vals = {"timeslot_id": old_timeslot_id}
    # Le cours déplacé reprend la semaine de l'ancienne place, s'ils sont tous deux en quinzaine.
    if old_timeslot_id is not None and old_week in ("A", "B") and other_week in ("A", "B"):
        other_vals["week_type"] = old_week
    try:
        other.update(db, {"timeslot_id": None})
        course.update(db, vals)
        if old_timeslot_id is not None:
            other.update(db, other_vals)
    except PlacementConflictError as e:
        db.rollback()
        return _conflict_response(e)
    return {"status": "success", "courses": _serialized_with_children([course, other])}


class SwapWeeksPayload(BaseModel):
    course_ids: list[int]


@router.post("/courses/swap-weeks")
def swap_weeks(payload: SwapWeeksPayload, db: Session = Depends(get_db)):
    """
    « Inverser A et B » : les cours en semaine A passent en B et inversement, en une seule
    transaction (spec.md, « Échanger les semaines A et B »). Changer les semaines une par une est
    impossible : le premier changement mettrait deux cours d'une paire dans la même semaine, ce que
    le contrôle de chevauchement refuse. Les cours sont donc retirés, puis replacés avec l'autre
    semaine. Seulement des cours placés, en semaine A ou B, non épinglés.
    """
    courses = [_readable_course(db, course_id) for course_id in dict.fromkeys(payload.course_ids)]
    if len(courses) < 2:
        raise ValueError(_("Sélectionnez au moins deux cours en semaine A et B."))
    for course in courses:
        week = getattr(course.week_type, "value", course.week_type)
        if course.timeslot_id is None or week not in ("A", "B"):
            raise ValueError(_("Seuls des cours placés en semaine A ou B peuvent échanger leurs semaines ({name}).", name=course.display_name))
        if course.is_pinned:
            raise ValueError(_("Impossible de changer la semaine d'un cours épinglé : déverrouillez-le d'abord."))
    places = {c.id: (c.timeslot_id, "B" if getattr(c.week_type, "value", c.week_type) == "A" else "A") for c in courses}
    try:
        for course in courses:
            course.update(db, {"timeslot_id": None})
        for course in courses:
            timeslot_id, week = places[course.id]
            course.update(db, {"timeslot_id": timeslot_id, "week_type": week})
    except PlacementConflictError as e:
        db.rollback()
        return _conflict_response(e)
    return {"status": "success", "courses": _serialized_with_children(courses)}


class CoursePlace(BaseModel):
    id: int
    timeslot_id: Optional[int] = None
    week_type: str
    duration_minutes: int


class RestorePlacesPayload(BaseModel):
    places: list[CoursePlace]


@router.post("/courses/restore-places")
def restore_places(payload: RestorePlacesPayload, db: Session = Depends(get_db)):
    """
    « Annuler » d'une notification de la grille (spec.md, « Annuler un geste sur la grille ») :
    remet des cours à la place qu'ils avaient avant le geste — créneau, semaine, durée —, en une
    seule transaction. Les cours sont d'abord tous retirés, puis remis : un échange s'annule ainsi
    sans chevauchement intermédiaire. Un cours épinglé depuis n'est pas touché ; un conflit (la grille
    a changé depuis) n'enregistre rien et renvoie 409.
    """
    places = {place.id: place for place in payload.places}
    courses = [_readable_course(db, course_id) for course_id in places]
    pinned = [c.display_name for c in courses if c.is_pinned]
    if pinned:
        raise ValueError(_("Impossible d'annuler : un cours a été épinglé depuis ({names}).", names=", ".join(pinned)))
    try:
        for course in courses:
            if course.timeslot_id is not None:
                course.update(db, {"timeslot_id": None})
        for course in courses:
            place = places[course.id]
            course.update(db, {"week_type": place.week_type, "duration_minutes": place.duration_minutes})
        for course in courses:
            place = places[course.id]
            if place.timeslot_id is not None:
                course.update(db, {"timeslot_id": place.timeslot_id})
    except PlacementConflictError as e:
        db.rollback()
        return _conflict_response(e)
    return {"status": "success", "courses": _serialized_with_children(courses)}


@router.get("/students/{student_id}/timetable")
def student_timetable(student_id: int, db: Session = Depends(get_db)):
    """
    Emploi du temps effectif d'un élève pour le filtre « Élèves » du visualiseur, avec les règles de
    l'emploi du temps imprimé (spec.md) : morceaux réellement suivis, « partiel » pour un cours
    partiellement remplacé, cours non suivis absents, à la date du jour (ou au premier jour de
    l'année scolaire). Droits : ceux de lecture de l'élève et des cours.
    """
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.student_timetable import fragment_rows, timetable_date
    _require_course_access(db, "read")
    items = Student.read(db, domain={"id": student_id})
    if not items:
        raise HTTPException(status_code=404, detail=_("Élève non trouvé"))
    student = items[0]
    on_date = timetable_date(db)
    return {
        "date": on_date.isoformat(),
        "student": {
            "id": student.id,
            "name": student.display_name,
            "division": student.division.display_name if student.division else None,
            "groups": sorted(cp.display_name for cp in student.class_parts),
        },
        "fragments": fragment_rows(db, student, on_date),
    }


@router.post("/structures/simulate-change")
def simulate_change(request_data: Dict[str, Any], db: Session = Depends(get_db)):
    _require_course_access(db, "read")
    action = request_data.get("action")
    resource_type = request_data.get("resource_type")
    resource_id = request_data.get("resource_id")

    impacted = []

    if action == "DELETE_RESOURCE" or action == "UPDATE_GROUP_PARTITION":
        courses_query = select(Course)
        if resource_type == "Teacher":
            courses_query = courses_query.filter(Course.teachers.any(Teacher.id == resource_id))
        elif resource_type == "NonTeachingStaff":
            courses_query = courses_query.filter(Course.non_teaching_staffs.any(NonTeachingStaff.id == resource_id))
        elif resource_type == "Classroom":
            courses_query = courses_query.filter(Course.classroom_requirements.any(CourseClassroomRequirement.classroom_id == resource_id))
        elif resource_type == "Division":
            courses_query = courses_query.filter(Course.divisions.any(Division.id == resource_id))
        elif resource_type == "Group":
            courses_query = courses_query.filter(Course.groups.any(Group.id == resource_id))
        else:
            return {
                "can_proceed": True,
                "impacted_sessions_count": 0,
                "impacted_sessions": []
            }

        # Filtre de lecture du moteur de droits (voir base.py::CRUDMixin._apply_access_read_filter)
        # — cette requête n'exécute jamais Course.read(), donc aucune protection automatique.
        courses_query = Course._apply_access_read_filter(db, courses_query)
        courses = db.execute(courses_query).scalars().unique().all()
        for c in courses:
            if c.timeslot_id is not None:
                ts = db.get(Timeslot, c.timeslot_id)
                ts_str = ts.display_name if ts else "Créneau Inconnu"
                
                t_name = c.teachers[0].display_name if c.teachers else "Sans Prof"
                d_name = c.divisions[0].name if c.divisions else "Sans Division"
                
                impacted.append({
                    "session_id": c.id,
                    "course_label": f"{c.subject_relation.short_name if c.subject_relation else 'Cours'} - {t_name} - {d_name}",
                    "timeslot": ts_str,
                    "reason": f"Modification ou suppression de la structure de {resource_type} associée"
                })
                
    return {
        "can_proceed": True,
        "impacted_sessions_count": len(impacted),
        "impacted_sessions": impacted
    }


@router.post("/structures/apply-change")
def apply_change(request_data: Dict[str, Any], db: Session = Depends(get_db)):
    _require_course_access(db, "write")
    action = request_data.get("action")
    resource_type = request_data.get("resource_type")
    resource_id = request_data.get("resource_id")

    deplaced_count = 0

    courses_query = select(Course)
    if resource_type == "Teacher":
        courses_query = courses_query.filter(Course.teachers.any(Teacher.id == resource_id))
    elif resource_type == "Classroom":
        courses_query = courses_query.filter(Course.classroom_requirements.any(CourseClassroomRequirement.classroom_id == resource_id))
    elif resource_type == "Division":
        courses_query = courses_query.filter(Course.divisions.any(Division.id == resource_id))
    elif resource_type == "Group":
        courses_query = courses_query.filter(Course.groups.any(Group.id == resource_id))
    else:
        return {
            "success": True,
            "deplaced_sessions_count": 0,
            "diagnostic_history_id": 42
        }

    # Filtre de lecture du moteur de droits — défense en profondeur : la mutation elle-même reste
    # de toute façon protégée par c.update() (chaque cours, individuellement) ci-dessous.
    courses_query = Course._apply_access_read_filter(db, courses_query)
    courses = db.execute(courses_query).scalars().unique().all()
    for c in courses:
        if c.timeslot_id is not None:
            c.update(db, {
                "timeslot_id": None,
                "classroom_requirement_ids": []
            })
            deplaced_count += 1
            
    db.flush()
    
    return {
        "success": True,
        "deplaced_sessions_count": deplaced_count,
        "diagnostic_history_id": 42
    }
