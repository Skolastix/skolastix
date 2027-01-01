"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import constrains, mark_as_copy
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.mef import Mef, MefService

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _MefExtension = Mef
else:
    _MefExtension = ModelExtension


class MefFrench(_MefExtension):
    __extends__ = Mef

    code_national = mapped_column(String(11), unique=True, index=True, nullable=True, info={"copy": mark_as_copy, "required": True, "after": "school_id", "label": N_("Code National (MEF10)"), "placeholder": N_("ex: 1001001211")})

    # Obligatoire pour ce module, mais facultatif en base (specs/archive/plan_modularite.md § 6.2) : la colonne
    # doit pouvoir rester vide si le module est retiré. `info["required"]` garde le champ obligatoire
    # dans le schéma publié, donc à l'écran ; cette règle le garde obligatoire à l'enregistrement.
    @constrains()
    def _check_code_national_required(self, db):
        if not self.code_national:
            raise ValueError(_('Le code national (MEF10) de la formation est obligatoire.'))


# Idem (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _MefServiceExtension = MefService
else:
    _MefServiceExtension = ModelExtension


class MefServiceFrench(_MefServiceExtension):
    __extends__ = MefService

    election_method_id = mapped_column(Integer, ForeignKey("ref_election_methods.id", ondelete="SET NULL"), nullable=True, info={"after": "discipline_id", "label": N_("Modalité d'élection")})
    election_method = relationship("RefElectionMethod", info={"after": None})
