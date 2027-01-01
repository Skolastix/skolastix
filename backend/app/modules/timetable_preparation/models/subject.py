"""Matière ETP (module timetable_preparation)."""
from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import true as sa_true
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.subject import Subject

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SubjectExtension = Subject
else:
    _SubjectExtension = ModelExtension


class SubjectPlanning(_SubjectExtension):
    __extends__ = Subject

    is_etp = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={"after": "color", "label": N_("Matière ETP")})


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _DisciplineExtension = Discipline
else:
    _DisciplineExtension = ModelExtension


class DisciplinePlanning(_DisciplineExtension):
    __extends__ = Discipline

    trmd_budgets = relationship("TrmdBudget", back_populates="discipline", passive_deletes="all", info={"after": "subject_ids", "label": N_("Budgets TRMD")})
