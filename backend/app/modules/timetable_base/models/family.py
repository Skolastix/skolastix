"""Cours d'une famille (module timetable_base), ajoutés à `Family` du module base_school."""
from typing import TYPE_CHECKING

from sqlalchemy.orm import relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.family import Family

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _FamilyExtension = Family
else:
    _FamilyExtension = ModelExtension


class FamilyTimetable(_FamilyExtension):
    __extends__ = Family

    courses = relationship("Course", back_populates="family", info={"after": "subject_ids", "label": N_("Cours")})
