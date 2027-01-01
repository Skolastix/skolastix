"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.parent import Parent

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ParentExtension = Parent
else:
    _ParentExtension = ModelExtension


class ParentFrench(_ParentExtension):
    __extends__ = Parent

    # Identifiant SIECLE (ResponsablesAvecAdresses/PERSONNE/@PERSONNE_ID) : posé par l'import,
    # jamais saisi à la main — c'est la clé qui permet de retrouver le MÊME parent d'une fratrie
    # plutôt que d'en recréer un exemplaire par enfant importé.
    siecle_id = mapped_column(String(20), unique=True, index=True, nullable=True, info={"copy": False, "after": "user_id", "label": N_("Identifiant SIECLE"), "readOnly": True})
    address_department_code = mapped_column(String(3), nullable=True, info={"after": "address_zipcode", "label": N_("Code département")})
