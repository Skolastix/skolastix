"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Session, mapped_column, relationship

from backend.app.core.models.base import constrains, related_field
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.ref_city import RefCity
from backend.app.core.i18n import _, N_


class RefCityFrench(ModelExtension):
    __extends__ = RefCity

    # Code officiel INSEE de la commune (SIECLE `CODE_COMMUNE_INSEE`/`CODE_COMMUNE_INSEE_NAISS`) :
    # une codification distincte du code postal, une commune pouvant avoir plusieurs codes postaux
    # et inversement. Sert de clé d'appariement pour la commune de naissance, alors que le code
    # postal + le nom servent de clé pour l'adresse (voir School._apply_school et RefCity ci-dessous).
    insee_code = mapped_column(String(5), nullable=True, info={"after": "zip_code", "label": N_("Code INSEE")})
    # Département calculé (voir _compute_department), stocké pour être filtrable et lu sans calcul ;
    # l'académie en découle, et celle de l'établissement découle de sa ville (School.academie_id).
    department_id = mapped_column(Integer, ForeignKey("ref_departments.id", ondelete="SET NULL"), nullable=True, info={
        "after": "insee_code", "label": N_("Département"), "readOnly": True,
        "help": N_("Déduit du code INSEE de la commune, à défaut de son code postal, pour une ville de France."),
    })
    academie_id = related_field("department", "academie_id", info={"after": None, "label": N_("Académie"), "resource": "ref_academies", "readOnly": True})

    # Relations de navigation
    department = relationship("RefDepartement", info={"after": None})

    @classmethod
    def _france_id(cls, db: Session) -> Optional[int]:
        from backend.app.modules.base_school.models.ref_country import RefCountry
        france = db.query(RefCountry.id).filter(RefCountry.code == "FR").first()
        return france.id if france else None

    @classmethod
    def default_get(cls, db: Session, context: dict, **kwargs) -> dict:
        """Avec ce module, une ville est en France sauf indication contraire."""
        defaults = dict(super().default_get(db, context, **kwargs) or {})
        defaults.setdefault("country_id", cls._france_id(db))
        return defaults

    @classmethod
    def create(cls, db: Session, vals: dict, **kwargs):
        """Même valeur par défaut pour une ville créée sans pays par un import (STS-web, SIECLE) :
        la France. Un pays vide donné explicitement reste vide."""
        if "country_id" not in vals:
            vals = {**vals, "country_id": cls._france_id(db)}
        return super().create(db, vals, **kwargs)

    @constrains("country_id", "insee_code", "zip_code")
    def _compute_department(self, db: Session, **kwargs):
        """Champ calculé et stocké (architecture.md § 15.F) : le département d'une ville de France
        (pays de code FR) se déduit de son code INSEE, toujours exact, à défaut de son code postal ;
        toute autre ville, ou une ville sans pays, n'en a pas."""
        self.department_id = compute_department_id(db, self.country_id, self.insee_code, self.zip_code)

    @constrains("name", "zip_code", "insee_code")
    def _check_name_zip_code_unique(self, db: Session, **kwargs):
        """Deux communes homonymes au même code postal ne sont des doublons que si leur code INSEE
        est le même : les arrondissements de Paris, créés par l'import SIECLE à partir du seul code
        INSEE de l'établissement d'origine (`eleves_import.py::_find_or_create_city_by_insee`),
        s'appellent tous « PARIS », sans code postal, mais restent des communes distinctes."""
        query = db.query(RefCity).filter(
            RefCity.name == self.name,
            RefCity.zip_code == self.zip_code,
            RefCity.id != (self.id or 0),
        )
        query = query.filter(RefCity.insee_code == self.insee_code) if self.insee_code else query.filter(RefCity.insee_code.is_(None))
        if query.first():
            raise ValueError(_("Une ville « {name} » avec le code postal « {zip_code} » existe déjà.", name=self.name, zip_code=self.zip_code))


def compute_department_id(db: Session, country_id, insee_code, zip_code) -> Optional[int]:
    """Département d'une ville (voir RefCityFrench._compute_department), partagé avec la migration
    1.4.0, qui l'applique aux villes déjà présentes."""
    from backend.app.modules.base_school.models.ref_country import RefCountry
    from backend.app.modules.base_school_french.models.ref_department import (
        RefDepartement, department_code_from_insee, department_code_from_zip,
    )
    if not country_id:
        return None
    country = db.get(RefCountry, country_id)
    if country is None or country.code != "FR":
        return None
    department = RefDepartement.find_by_code(db, department_code_from_insee(insee_code) or department_code_from_zip(zip_code))
    return department.id if department else None
