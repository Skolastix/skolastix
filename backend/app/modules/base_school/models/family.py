from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_

class Family(Base):
    __tablename__ = "families"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la famille"), "placeholder": N_("ex: FAM1")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom de la famille"), "placeholder": N_("ex: Sciences")})
    resource_type: Mapped[str] = mapped_column(String(20), nullable=False, info={"label": N_("Type de ressource"), "placeholder": N_("ex: Subject")}) # 'Subject', 'Course', 'Teacher', 'Classroom'

    # Relations de navigation
    subjects: Mapped[list["Subject"]] = relationship("Subject", back_populates="family", info={"label": N_("Matières")})
