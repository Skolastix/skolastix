"""Limites de poids pédagogique de l'établissement (module timetable_base), ajoutées à `School` du module base_school."""
from typing import TYPE_CHECKING

from sqlalchemy import Float
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.school import School

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SchoolExtension = School
else:
    _SchoolExtension = ModelExtension


class SchoolTimetable(_SchoolExtension):
    __extends__ = School

    # Limites de poids pédagogique (matières lourdes)
    max_pedagogic_weight_per_day = mapped_column(Float, nullable=True, info={"after": "phone", "label": N_("Poids pédagogique max par jour"), "min": "0.0", "step": "0.5"})
    max_pedagogic_weight_per_morning = mapped_column(Float, nullable=True, info={"after": "max_pedagogic_weight_per_day", "label": N_("Poids pédagogique max par matinée"), "min": "0.0", "step": "0.5"})
    max_pedagogic_weight_per_afternoon = mapped_column(Float, nullable=True, info={"after": "max_pedagogic_weight_per_morning", "label": N_("Poids pédagogique max par après-midi"), "min": "0.0", "step": "0.5"})
