"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import Session, mapped_column

from backend.app.core.models.base import constrains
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
