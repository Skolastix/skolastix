from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column, relationship, Session
from sqlalchemy import Integer, String, ForeignKey
from backend.app.core.models.base import Base, constrains, mark_as_copy
from backend.app.core.i18n import _, N_


class RefCity(Base):
    __tablename__ = "ref_cities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"copy": mark_as_copy, "label": N_("Ville")})
    country_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_countries.id", ondelete="RESTRICT"), nullable=True, info={"label": N_("Pays")})
    zip_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Code postal")})

    # Relations de navigation
    country: Mapped[Optional["RefCountry"]] = relationship("RefCountry")

    @constrains("name", "zip_code")
    def _check_name_zip_code_unique(self, db: Session):
        existing = db.query(RefCity).filter(
            RefCity.name == self.name,
            RefCity.zip_code == self.zip_code,
            RefCity.id != (self.id or 0),
        ).first()
        if existing:
            raise ValueError(_("Une ville « {name} » avec le code postal « {zip_code} » existe déjà.", name=self.name, zip_code=self.zip_code))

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
