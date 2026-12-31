from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.family import Family
    from backend.app.modules.base_school.models.mef import MefService


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(15), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la matière"), "placeholder": N_("ex: MATHS")})
    short_name: Mapped[str] = mapped_column(String(30), nullable=False, info={"label": N_("Libellé court"), "placeholder": N_("ex: Maths")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Libellé long"), "placeholder": N_("ex: Mathématiques")})
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#CCCCCC", info={"label": N_("Code couleur"), "type": "color", "placeholder": N_("ex: #3498DB")})
    is_specialty: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Matière de Spécialité")})
    # pedagogic_weight : ajouté par le module timetable_base.
    # is_excluded_from_sts : ajouté par le module timetable_french (exclusion de la remontée STS).
    
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Discipline")})
    family_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("families.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Famille")})

    # Relations de navigation
    discipline: Mapped[Optional["Discipline"]] = relationship("Discipline", back_populates="subjects")
    family: Mapped[Optional["Family"]] = relationship("Family", back_populates="subjects")
    mef_services: Mapped[list["MefService"]] = relationship("MefService", back_populates="subject", passive_deletes="all", info={"label": N_("Services MEF")})
