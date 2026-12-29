import re
import unicodedata
from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column, Session
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


def normalize_country_name(name: Optional[str]) -> str:
    """Nom de pays comparable : sans accents, en capitales, ponctuation réduite à une espace —
    « Côte d’Ivoire » et le libellé SIECLE « COTE D'IVOIRE » donnent tous deux « COTE D IVOIRE »."""
    # Accents retirés (marques combinantes seules) ; tout autre signe, apostrophe typographique
    # comprise, devient une espace.
    unaccented = "".join(c for c in unicodedata.normalize("NFKD", name or "") if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", unaccented.upper()).split())


class RefCountry(Base):
    """
    Pays. La nomenclature ISO 3166-1 (code en deux lettres, nom français de la base CLDR) est livrée
    par `base_school/data/ref_countries.json` et suit le fichier à chaque version du module. Un pays
    absent du fichier (libellé SIECLE sans équivalent) reste possible, sans code.
    """
    __tablename__ = "ref_countries"
    # Par nom, accents ignorés (voir CRUDMixin.order_clauses) : un pays créé avant la liste ISO
    # (import SIECLE, saisie) garde un petit id, mais pas la tête de liste.
    __default_order__ = "name"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Code ISO 3166-1 alpha-2 (FR, BE…), facultatif : SIECLE ne donne que le libellé du pays
    # (LL_PAYS), et l'import crée le pays par son nom (eleves_import.py::_find_or_create_country).
    code: Mapped[Optional[str]] = mapped_column(String(3), nullable=True, unique=True, info={"copy": False, "label": N_("Code"), "placeholder": N_("ex: FR"), "help": N_("Code ISO 3166-1 du pays, en deux lettres.")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Pays")})

    @classmethod
    def find_by_name(cls, db: Session, name: Optional[str]) -> Optional["RefCountry"]:
        """Pays dont le nom normalisé est celui donné (voir normalize_country_name), le nom exact
        d'abord : un import SIECLE retrouve « France » à partir de « FRANCE »."""
        wanted = normalize_country_name(name)
        if not wanted:
            return None
        exact = db.query(cls).filter(cls.name == name).first()
        if exact is not None:
            return exact
        return next((country for country in db.query(cls).order_by(cls.id) if normalize_country_name(country.name) == wanted), None)
