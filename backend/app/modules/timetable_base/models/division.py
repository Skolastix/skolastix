"""
La classe dans l'emploi du temps (module timetable_base) : ses cours, sa salle préférée, ses
limites horaires (tirées de ResourceConstraint) et l'impression de son emploi du temps. Ajoutés à
`Division` du module base_school.
"""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.timetable_base.models.constraint import HasResourceConstraint

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _DivisionExtension = Division
else:
    _DivisionExtension = ModelExtension


class DivisionTimetable(HasResourceConstraint, _DivisionExtension):
    __extends__ = Division
    # Limites horaires (max_hours_per_day…), tirées de la ligne ResourceConstraint de la ressource :
    # relation, champs liés, création et suppression de la ligne portés par le mixin (constraint.py).
    _resource_type = "Division"

    # Suppression : les cours placés qui utilisent cette classe quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.divisions.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        self._check_instance_access(db, "unlink")
        unplace_courses(db, Course.divisions.any(id=self.id))
        return super().delete(db, **kwargs)

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher (teacher.py)
    # pour le commentaire complet, même patron mutualisé sur les 7 ressources liées à un cours.
    # Les actions de base_school (« Supprimer les liens facultatifs ») sont reprises.
    __actions__ = Division.__actions__ + [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_division",
        },
        {
            # Une page par élève, aménagements compris (spec.md, « Élèves détachés »).
            "id": "print_student_timetables",
            "label": N_("Imprimer les emplois du temps des élèves"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_division_students",
        },
    ]

    preferred_classroom_id = mapped_column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, info={"after": "main_teacher_id", "label": N_("Salle préférée")})

    preferred_classroom = relationship("Classroom", foreign_keys=[preferred_classroom_id], info={"after": None})
    courses = relationship("Course", secondary="course_divisions", back_populates="divisions", passive_deletes="all", info={"copy": False, "after": "partition_ids", "label": N_("Cours")})
