from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import false as sa_false
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.service import Service

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _ServiceExtension = Service
else:
    _ServiceExtension = ModelExtension


class ServiceSts(_ServiceExtension):
    __extends__ = Service

    # Exclusion de la remontée STS, recopiée du gabarit et réécrasée à chaque modification de
    # celui-ci : c'est un champ miroir.
    is_excluded_from_sts = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Exclure de la remontée STS"), "after": "weekly_duration_split_minutes"})

    _MEF_SERVICE_MIRROR_FIELDS = Service._MEF_SERVICE_MIRROR_FIELDS + ("is_excluded_from_sts",)
