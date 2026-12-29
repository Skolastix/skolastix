from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_

class PeriodType(Base):
    __tablename__ = "period_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Libellé du type de période"), "placeholder": N_("ex: Trimestre")})

    # Relations de navigation
    periods: Mapped[list["Period"]] = relationship("Period", back_populates="period_type", passive_deletes="all", info={"copy": True, "label": N_("Périodes")})
