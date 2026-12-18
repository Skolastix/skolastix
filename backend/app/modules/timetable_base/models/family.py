"""Cours d'une famille (module timetable_base), ajoutés à `Family` du module base_school."""
from sqlalchemy.orm import relationship

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.family import Family
from backend.app.core.i18n import N_


class FamilyTimetable(ModelExtension):
    __extends__ = Family

    courses = relationship("Course", back_populates="family", info={"after": "subject_ids", "label": N_("Cours")})
