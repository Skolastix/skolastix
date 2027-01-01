from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.ref_city import RefCity


class RefExternalSchool(Base):
    """
    Établissement d'origine d'un élève (SIECLE `SCOLARITE_AN_DERNIER`), alimenté dynamiquement à
    l'import de la fiche élève : `name` (DENOM_PRINC) est la clé de dernier recours, `rne_code`
    (CODE_RNE) la clé préférée quand le fichier le fournit — un établissement hors académie ou à
    l'étranger peut ne pas en avoir.
    """

    __tablename__ = "ref_external_schools"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Autre établissement")})
    long_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, info={"label": N_("Dénomination complémentaire")})
    sigle: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Sigle")})
    address_line1: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 1)")})
    address_line2: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 2)")})
    address_line3: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 3)")})
    address_line4: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 4)")})
    po_box: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Boîte postale")})
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Email")})
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone")})
    city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Commune")})

    city: Mapped[Optional["RefCity"]] = relationship("RefCity")
