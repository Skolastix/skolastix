from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.timetable_base.models.course import Course


class Modality(Base):
    """
    Modalité de cours, issue de la Base Académique des Nomenclatures : cours général, travaux
    dirigés, travaux pratiques, atelier… C'est le `CODE_MOD_COURS` porté par chaque `SERVICE` du
    flux STS.

    Donnée de référence nationale, présente dans toutes les bases de production : seedée par
    init_db.py et non par init_demo.py, au même titre que RefGrade.

    À ne pas confondre avec RefServiceMode (« modalité de service »), qui qualifie le service de
    l'enseignant et non le type d'enseignement dispensé.
    """
    __tablename__ = "modalities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(4), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code"), "placeholder": N_("ex: CG")})
    name: Mapped[str] = mapped_column(String(30), nullable=False, info={"label": N_("Libellé court"), "placeholder": N_("ex: COURS")})
    long_name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Libellé long"), "placeholder": N_("ex: COURS GENERAL")})
    # is_sts_compliant (conformité à la nomenclature STS-web, et sa protection) : ajouté par le
    # module timetable_french, qui livre aussi les modalités de la nomenclature nationale.

    # Relations de navigation
    courses: Mapped[list["Course"]] = relationship("Course", back_populates="modality", passive_deletes="all", info={"label": N_("Cours")})
