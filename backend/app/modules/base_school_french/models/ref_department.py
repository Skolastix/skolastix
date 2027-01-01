from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school_french.models.ref_academie import RefAcademie


def department_code_from_insee(insee_code: Optional[str]) -> Optional[str]:
    """Département d'une commune d'après son code INSEE, toujours exact : deux premiers caractères
    (« 75056 » → « 75 », « 2A004 » → « 2A »), trois en outre-mer (« 97411 » → « 974 »)."""
    code = (insee_code or "").strip().upper()
    if len(code) != 5:
        return None
    return code[:3] if code[:2] in ("97", "98") else code[:2]


def department_code_from_zip(zip_code: Optional[str]) -> Optional[str]:
    """Département d'après le code postal, à défaut de code INSEE : deux premiers chiffres, trois
    en outre-mer, et pour la Corse (20…) 2A en dessous de 20200, 2B au-delà. Faux pour quelques
    communes desservies depuis le département voisin et pour des codes CEDEX : celles que
    l'annuaire de l'Éducation nationale fait connaître sont livrées avec leur code INSEE
    (`data/ref_cities.json`)."""
    code = (zip_code or "").strip()
    if len(code) != 5 or not code.isdigit():
        return None
    if code[:2] in ("97", "98"):
        return code[:3]
    if code[:2] == "20":
        return "2A" if code < "20200" else "2B"
    return code[:2]


class RefDepartement(Base):
    """
    Département français, ou collectivité d'outre-mer (975 Saint-Pierre-et-Miquelon… 988
    Nouvelle-Calédonie), et l'académie dont il relève — chaque département relève d'une seule
    académie. Nomenclature livrée par `data/ref_departments.json` (code INSEE du département), qui
    suit le fichier à chaque version du module. Le département d'une ville en est déduit
    (`RefCity.department_id`), et l'académie d'un établissement de sa ville.
    """
    __tablename__ = "ref_departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(3), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code"), "placeholder": N_("ex: 75")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Département"), "placeholder": N_("ex: Paris")})
    academie_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_academies.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Académie")})

    # Relations de navigation
    academie: Mapped["RefAcademie"] = relationship("RefAcademie", back_populates="departments")

    @classmethod
    def find_by_code(cls, db: Session, code: Optional[str]) -> Optional["RefDepartement"]:
        return db.query(cls).filter(cls.code == code).first() if code else None
