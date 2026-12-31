from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school_french.models.ref_department import RefDepartement


class RefAcademie(Base):
    """
    Académie — `PARAMETRES/UAJ/ACADEMIE` du flux STS.

    Nomenclature nationale livrée par `data/ref_academies.json` (codes de la BCN, ceux du flux
    STS : 01 Paris… 70 Normandie), qui suit le fichier à chaque version du module. Chaque
    département relève d'une académie (`RefDepartement.academie_id`) ; l'académie d'un
    établissement se lit sur sa ville (`School.academie_id`, champ lié).
    """
    __tablename__ = "ref_academies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code"), "placeholder": N_("ex: 01")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Académie"), "placeholder": N_("ex: PARIS")})

    # Relations de navigation
    departments: Mapped[list["RefDepartement"]] = relationship("RefDepartement", back_populates="academie", passive_deletes="all", info={"label": N_("Départements")})
