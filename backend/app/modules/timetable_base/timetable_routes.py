"""
Routes propres à `timetable_base` sous /api/timetable.

Il n'en reste qu'une : l'emploi du temps effectif d'un élève (filtre « Élèves » du visualiseur),
une LECTURE calculée (morceaux réellement suivis, cours partiellement remplacés) qui n'est pas un
enregistrement d'une ressource. Les six routes de placement de la grille (`reset`,
`PUT courses/{id}`, `place-displacing`, `swap`, `swap-weeks`, `restore-places`) sont devenues des
méthodes de `Course`, appelées par le mécanisme générique (`models/course_placement_actions.py`,
audit d'architecture GEN-5) ; `simulate-change` et `apply-change` ont été supprimées avec SEP-4
(suppression avec impact dans `delete()`).

État du calcul, score, aide au placement (heatmap) et arrêt : routes du module timetable_solver
(modules/timetable_solver/timetable_routes.py), mêmes adresses.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.access_control import require_model_access
from backend.app.core.database import get_db
from backend.app.core.errors import RecordNotFoundError
from backend.app.core.i18n import _

router = APIRouter(prefix="/api/timetable")


@router.get("/students/{student_id}/timetable")
def student_timetable(student_id: int, db: Session = Depends(get_db)):
    """
    Emploi du temps effectif d'un élève pour le filtre « Élèves » du visualiseur, avec les règles de
    l'emploi du temps imprimé (spec.md) : morceaux réellement suivis, « partiel » pour un cours
    partiellement remplacé, cours non suivis absents, à la date du jour (ou au premier jour de
    l'année scolaire). Droits : ceux de lecture de l'élève et des cours.
    """
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.student_timetable import fragment_rows, timetable_date
    require_model_access(db, Course, "read")
    items = Student.read(db, domain={"id": student_id})
    if not items:
        raise RecordNotFoundError(_("Élève non trouvé"))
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


