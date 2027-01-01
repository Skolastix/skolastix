"""
Le personnel non enseignant dans l'emploi du temps (module timetable_base) : ses cours et
l'impression de son emploi du temps. Ajoutés à `NonTeachingStaff` du module base_school.
"""
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _NonTeachingStaffExtension = NonTeachingStaff
else:
    _NonTeachingStaffExtension = ModelExtension


class NonTeachingStaffTimetable(_NonTeachingStaffExtension):
    __extends__ = NonTeachingStaff

    # Suppression : les cours placés qui utilisent ce personnel quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.non_teaching_staffs.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        self._check_instance_access(db, "unlink")
        unplace_courses(db, Course.non_teaching_staffs.any(id=self.id))
        return super().delete(db, **kwargs)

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
