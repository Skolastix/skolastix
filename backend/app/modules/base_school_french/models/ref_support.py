from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base
from backend.app.core.i18n import N_


class RefSupport(Base):
    __tablename__ = "ref_supports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, info={"label": N_("Support")})
