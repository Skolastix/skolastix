"""Attributs français ajoutés par le module base_school_french (voir specs/archive/plan_modularite.md § 6.3)."""
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.service import Service

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ServiceExtension = Service
else:
    _ServiceExtension = ModelExtension


class ServiceFrench(_ServiceExtension):
    __extends__ = Service

    election_method_id = mapped_column(Integer, ForeignKey("ref_election_methods.id", ondelete="SET NULL"), nullable=True, info={"after": "discipline_id", "label": N_("Modalité d'élection")})
    election_method = relationship("RefElectionMethod", info={"after": None})

    # Champ miroir du gabarit MefService (voir Service._MEF_SERVICE_MIRROR_FIELDS).
    _MEF_SERVICE_MIRROR_FIELDS = Service._MEF_SERVICE_MIRROR_FIELDS + ("election_method_id",)
