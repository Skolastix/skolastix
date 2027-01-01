from typing import TYPE_CHECKING, Optional

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.timetable_base.models.course import Course


class RefPacteMission(Base):
    __tablename__ = "ref_pacte_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Mission Pacte")})
    long_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, info={"label": N_("Intitulé long")})

    # Course.mission_id pointe désormais ici (voir architecture.md) — l'ancien modèle Mission,
    # dédié, a été supprimé au profit de ce référentiel déjà existant.
    courses: Mapped[list["Course"]] = relationship("Course", back_populates="mission", info={"label": N_("Cours")})
