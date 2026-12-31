from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import false as sa_false
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.division import Division

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _DivisionExtension = Division
else:
    _DivisionExtension = ModelExtension


class DivisionSts(_DivisionExtension):
    __extends__ = Division

    # Exclusion de la remontée STS, niveau 2 sur 3 (voir Course.is_exported_to_sts). C'est la
    # classe dite « hors DHG » : une classe qui ne doit pas être prise en compte lors de la
    # remontée des services.
    is_excluded_from_sts = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Exclure de la remontée STS"), "after": "color"})
