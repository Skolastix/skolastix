from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.ref_country import RefCountry


class RefCity(Base):
    __tablename__ = "ref_cities"
    # Une ville par nom et code postal. Une ville sans code postal n'est pas contrôlée (deux NULL sont
    # distincts pour la base) : les arrondissements de Paris, créés par l'import SIECLE à partir du
    # seul code INSEE, s'appellent tous « PARIS », sans code postal (core/models/unique.py).
    _unique = [
        ("uq_ref_cities_name_zip_code", ("name", "zip_code"), N_("Une ville du même nom avec le même code postal existe déjà.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"copy": mark_as_copy, "label": N_("Ville")})
    country_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_countries.id", ondelete="RESTRICT"), nullable=True, info={"label": N_("Pays")})
    zip_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Code postal")})

    # Relations de navigation
    country: Mapped[Optional["RefCountry"]] = relationship("RefCountry")

    @classmethod
    def find_by_name_zip(cls, db: Session, name: Optional[str], zip_code: Optional[str]) -> Optional["RefCity"]:
        """Ville d'après son nom et son code postal, nom comparé sans accents ni casse : les imports
        écrivent « SAINT-MARTIN », une ville livrée ou saisie « Saint-Martin ». Le nom exact
        l'emporte si les deux graphies coexistent."""
        from backend.app.modules.base_school.models.ref_country import normalize_country_name as normalize

        candidates = db.query(cls).filter(cls.zip_code == zip_code).order_by(cls.id).all()
        exact = next((city for city in candidates if city.name == name), None)
        if exact is not None:
            return exact
        wanted = normalize(name)
        return next((city for city in candidates if normalize(city.name) == wanted), None)
