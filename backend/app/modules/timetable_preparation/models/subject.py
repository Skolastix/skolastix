"""Matière ETP (module timetable_preparation)."""
from sqlalchemy import Boolean
from sqlalchemy import true as sa_true
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.subject import Subject


class SubjectPlanning(ModelExtension):
    __extends__ = Subject

    is_etp = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={"after": "color", "label": N_("Matière ETP")})


class DisciplinePlanning(ModelExtension):
    __extends__ = Discipline

    trmd_budgets = relationship("TrmdBudget", back_populates="discipline", passive_deletes="all", info={"after": "subject_ids", "label": N_("Budgets TRMD")})
