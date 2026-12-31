"""
L'enseignant dans l'emploi du temps (module timetable_base) : ses cours, sa matière et sa salle
préférées, ses limites horaires (tirées de ResourceConstraint) et l'impression de son emploi du
temps. Ajoutés à `Teacher` du module base_school.
"""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import constrains
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.constraint import HasResourceConstraint

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _TeacherExtension = Teacher
else:
    _TeacherExtension = ModelExtension


class TeacherTimetable(HasResourceConstraint, _TeacherExtension):
    __extends__ = Teacher
    # Limites horaires (max_hours_per_day…), tirées de la ligne ResourceConstraint de la ressource :
    # relation, champs liés, création et suppression de la ligne portés par le mixin (constraint.py).
    _resource_type = "Teacher"

    # Suppression : les cours placés qui utilisent ce professeur quittent la grille, dans la même
    # transaction (audit SEP-4, voir placement_impact.py).
    def delete_confirmations(self, db: Session, **kwargs):
        from backend.app.core.models.base import merge_confirmations
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_confirmation
        return merge_confirmations(super().delete_confirmations(db, **kwargs), unplace_confirmation(db, self, Course.teachers.any(id=self.id)))

    def delete(self, db: Session, **kwargs):
        from backend.app.modules.timetable_base.models.course import Course
        from backend.app.modules.timetable_base.models.placement_impact import unplace_courses
        self._check_instance_access(db, "unlink")
        unplace_courses(db, Course.teachers.any(id=self.id))
        return super().delete(db, **kwargs)

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — un seul gabarit mutualisé
    # sur les 7 ressources pouvant être liées à un cours, voir aussi NonTeachingStaff, Classroom,
    # Material, Division, Group, ClassPart.
    __actions__ = [
        {
            "id": "print_timetable",
            "label": N_("Imprimer l'emploi du temps"),
            "type": "report",
            "icon": "fa-print",
            "report": "timetable_teacher",
        },
    ]

    # Nullable : un prof peut ne déclarer aucune matière préférée, même s'il a des matières
    # enseignées (subject_ids) — cf. _sync_preferred_subject ci-dessous pour le seul cas où ce
    # champ est calculé automatiquement plutôt que saisi librement.
    preferred_subject_id = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=True, info={"after": "school_id", "label": N_("Matière préférée")})
    preferred_classroom_id = mapped_column(Integer, ForeignKey("classrooms.id", ondelete="SET NULL"), nullable=True, info={"after": "preferred_subject_id", "label": N_("Salle préférée")})

    courses = relationship("Course", secondary="course_teachers", back_populates="teachers", passive_deletes="all", info={"copy": False, "before": "subject_ids", "label": N_("Cours")})
    preferred_subject = relationship("Subject", foreign_keys=[preferred_subject_id], info={"after": None})
    preferred_classroom = relationship("Classroom", foreign_keys=[preferred_classroom_id], info={"after": None})

    @constrains("subject_ids", "preferred_subject_id")
    def _sync_preferred_subject(self, db: Session):
        """
        S'il n'y a qu'une seule matière enseignée, la matière préférée est nécessairement
        celle-là — champ calculé et stocké dans ce cas précis (pattern déjà utilisé ailleurs,
        ex: ServiceRepartition.name), pas une simple validation qui rejetterait la sauvegarde :
        avec un seul choix possible, il n'y a rien à demander explicitement à l'utilisateur.
        Dans tous les autres cas (0 ou plusieurs matières enseignées), preferred_subject_id reste
        un champ librement éditable.
        """
        if len(self.subjects) == 1:
            self.preferred_subject_id = self.subjects[0].id
