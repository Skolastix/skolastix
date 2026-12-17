"""Préférences d'affectation des enseignants par niveau, créées avec chaque niveau (module timetable_preparation)."""
from sqlalchemy.orm import Session

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.ref_grade import RefGrade


class RefGradePlanning(ModelExtension):
    __extends__ = RefGrade

    @classmethod
    def create(cls, db: Session, vals: dict, **kwargs):
        """
        Cascade de création symétrique à Teacher.create() (même patron que MefService/MefDivision
        -> Service, architecture.md §15.G) : un nouveau niveau reçoit automatiquement une ligne
        TeacherGradePreference pour chaque enseignant déjà existant.
        """
        instance = super().create(db, vals, **kwargs)
        from backend.app.modules.base_school.models.teacher import Teacher
        from backend.app.modules.timetable_preparation.models.teacher_grade_preference import TeacherGradePreference
        for teacher in db.query(Teacher).all():
            TeacherGradePreference.generate_default(db, teacher, instance)
        return instance
