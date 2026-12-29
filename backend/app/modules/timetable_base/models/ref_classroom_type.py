from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


class RefClassroomType(Base):
    __tablename__ = "ref_classroom_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom")})
    long_name: Mapped[str] = mapped_column(String(255), nullable=False, info={"label": N_("Libellé long")})
