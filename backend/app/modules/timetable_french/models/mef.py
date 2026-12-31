from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import false as sa_false
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.mef import MefService

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _MefServiceExtension = MefService
else:
    _MefServiceExtension = ModelExtension


class MefServiceSts(_MefServiceExtension):
    __extends__ = MefService

    # Exclusion de la remontée STS, niveau 3 sur 3 (voir Course.is_exported_to_sts). Pendant de la
    # coche « ne remonte pas sur STS-Web » portée par la ligne de TRM. Champ MIROIR : toute
    # modification du gabarit la réécrase sur les Service générés (voir
    # Service._MEF_SERVICE_MIRROR_FIELDS, complété par service.py), donc sur les cours qui en
    # descendent.
    is_excluded_from_sts = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Exclure de la remontée STS"), "after": "reduced_group_student_count"})
