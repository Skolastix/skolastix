from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_

class Discipline(Base):
    __tablename__ = "disciplines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la discipline"), "placeholder": N_("ex: L0100")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom complet"), "placeholder": N_("ex: Mathématiques")})

    # Relations de navigation
    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="discipline", passive_deletes="all", info={"label": N_("Matières")})
