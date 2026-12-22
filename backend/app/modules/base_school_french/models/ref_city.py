"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.ref_city import RefCity
from backend.app.core.i18n import N_


class RefCityFrench(ModelExtension):
    __extends__ = RefCity

    # Code officiel INSEE de la commune (SIECLE `CODE_COMMUNE_INSEE`/`CODE_COMMUNE_INSEE_NAISS`) :
    # une codification distincte du code postal, une commune pouvant avoir plusieurs codes postaux
    # et inversement. Sert de clé d'appariement pour la commune de naissance, alors que le code
    # postal + le nom servent de clé pour l'adresse (voir School._apply_school et RefCity ci-dessous).
    insee_code = mapped_column(String(5), nullable=True, info={"after": "zip_code", "label": N_("Code INSEE")})
