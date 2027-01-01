"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.ref_external_school import RefExternalSchool

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _RefExternalSchoolExtension = RefExternalSchool
else:
    _RefExternalSchoolExtension = ModelExtension


class RefExternalSchoolFrench(_RefExternalSchoolExtension):
    __extends__ = RefExternalSchool

    rne_code = mapped_column(String(8), unique=True, nullable=True, info={"copy": False, "after": "long_name", "label": N_("Code UAI (RNE)")})
