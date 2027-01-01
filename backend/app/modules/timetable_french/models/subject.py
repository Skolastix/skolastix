from typing import TYPE_CHECKING

from sqlalchemy import Boolean
from sqlalchemy import false as sa_false
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.subject import Subject

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SubjectExtension = Subject
else:
    _SubjectExtension = ModelExtension


class SubjectSts(_SubjectExtension):
    __extends__ = Subject

    # Exclusion de la remontée STS, niveau 1 sur 3 (voir Course.is_exported_to_sts). C'est la
    # matière dite « filtrable » : une matière de service intérieur (repas, réunion, permanence)
    # est ignorée dans les emplois du temps communiqués à l'académie.
    is_excluded_from_sts = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Exclure de la remontée STS"), "after": "pedagogic_weight"})
