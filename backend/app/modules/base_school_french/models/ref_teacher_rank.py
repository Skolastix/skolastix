from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


class RefTeacherRank(Base):
    """
    Grades de carrière d'un enseignant (Classe normale, Hors classe…) — anciennement `RefLevel`,
    renommé en version 1.1.0 du module : il ne s'agit pas des niveaux scolaires (`RefGrade`).
    """
    __tablename__ = "ref_teacher_ranks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Code du flux STS (INDIVIDU/FONCTION, INDIVIDU/GRADE) : c'est LA clé d'appariement à
    # l'import, qui crée la ligne si le code est inconnu plutôt que de perdre l'information.
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Grade")})
