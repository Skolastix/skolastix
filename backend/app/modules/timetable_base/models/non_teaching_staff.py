"""
Le personnel non enseignant dans l'emploi du temps (module timetable_base) : ses cours et
l'impression de son emploi du temps. Ajoutés à `NonTeachingStaff` du module base_school.
"""
from sqlalchemy.orm import relationship

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
from backend.app.core.i18n import N_


class NonTeachingStaffTimetable(ModelExtension):
    __extends__ = NonTeachingStaff

    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_non_teaching_staff",
        },
    ]

    courses = relationship("Course", secondary="course_non_teaching_staffs", back_populates="non_teaching_staffs", passive_deletes="all", info={"copy": False, "after": None, "label": N_("Cours")})
