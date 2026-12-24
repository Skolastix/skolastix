from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


class RefAre(Base):
    __tablename__ = "ref_ares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("ARE")})
    long_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, info={"label": N_("Intitulé long")})
