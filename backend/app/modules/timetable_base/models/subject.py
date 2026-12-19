"""Poids pédagogique et cours d'une matière (module timetable_base), ajoutés à `Subject` du module base_school."""
from sqlalchemy import Float
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.subject import Subject
from backend.app.core.i18n import N_


class SubjectTimetable(ModelExtension):
    __extends__ = Subject

    # server_default : une colonne ajoutée par un module doit pouvoir être remplie sans lui (règle 1 de
    # core/modules/extension.py) — même valeur que le défaut applicatif.
    pedagogic_weight = mapped_column(Float, nullable=False, default=1.0, server_default="1.0", info={"after": "is_specialty", "label": N_("Poids Pédagogique"), "min": 0.1, "max": 10.0, "step": "0.1"})

    courses = relationship("Course", back_populates="subject_relation", passive_deletes="all", info={"after": "mef_service_ids", "label": N_("Cours")})
