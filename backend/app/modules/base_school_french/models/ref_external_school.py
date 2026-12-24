"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.ref_external_school import RefExternalSchool
from backend.app.core.i18n import N_


class RefExternalSchoolFrench(ModelExtension):
    __extends__ = RefExternalSchool

    rne_code = mapped_column(String(8), unique=True, nullable=True, info={"copy": False, "after": "long_name", "label": N_("Code UAI (RNE)")})
