from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base
from backend.app.core.i18n import N_


class RefParticularMission(Base):
    __tablename__ = "ref_particular_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, info={"label": N_("Mission particulière")})
