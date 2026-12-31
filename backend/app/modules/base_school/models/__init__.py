# ruff: noqa: I001
# Ordre des imports voulu, à ne pas trier : c'est l'ordre d'enregistrement des modèles. Il fixe
# l'ordre de définition des tables (`Base.metadata.tables`), que suit la suppression en cascade
# (`_cascade_delete_dependents`, core/models/base.py), et l'ordre d'inscription des champs stockés
# (core/models/stored.py).
"""
Modèles du module `base_school`. Chaque fichier est importé explicitement — rien n'est découvert
automatiquement (un test vérifie qu'aucun fichier qui définit un modèle, une extension, un
assistant ou un rapport n'est oublié).
"""
from . import gender  # noqa: F401
from . import parent, school, discipline, family, subject, mef, teacher, division, group, student  # noqa: F401
from . import period, period_type, holidays, service, non_teaching_staff  # noqa: F401
from . import (  # noqa: F401
    ref_grade, ref_external_school, ref_title, ref_country, ref_exit_reason, ref_regime,
    ref_accompaniment_project_type, ref_relative_link, ref_legal_guardian, ref_job, ref_city,
)
from . import settings  # noqa: F401  (paramètres système du module : déclarations et contrôles)
from . import user_accounts  # noqa: F401  (personnes rattachées aux comptes)
