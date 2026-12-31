# ruff: noqa: I001
# Ordre des imports voulu, à ne pas trier : c'est l'ordre d'enregistrement des modèles. Il fixe
# l'ordre de définition des tables (`Base.metadata.tables`), que suit la suppression en cascade
# (`_cascade_delete_dependents`, core/models/base.py).
from . import sts_compliance  # noqa: F401
from . import (  # noqa: F401
    ref_academie, ref_department, ref_administrative_group, ref_affectation_mode, ref_degree, ref_election_method,
    ref_function, ref_inspector, ref_teacher_rank, ref_service_mode, ref_support, ref_support_type,
)
from . import school, subject, teacher, student, parent, mef, service, ref_city, ref_external_school  # noqa: F401
from . import naming, inline_columns  # noqa: F401
from . import sts_naming, sts_flux, eleves_flux, eleves_export, ref_lookup, zip_xml  # noqa: F401
from . import settings  # noqa: F401
