from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.subject import Subject


class Discipline(Base):
    __tablename__ = "disciplines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la discipline"), "placeholder": N_("ex: L0100")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom complet"), "placeholder": N_("ex: Mathématiques")})

    # Relations de navigation
    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="discipline", passive_deletes="all", info={"label": N_("Matières")})
