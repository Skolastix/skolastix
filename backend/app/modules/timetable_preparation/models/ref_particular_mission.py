from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy


class RefParticularMission(Base):
    __tablename__ = "ref_particular_missions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Mission particulière")})
