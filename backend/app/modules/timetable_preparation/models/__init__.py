# ruff: noqa: I001
# Ordre des imports voulu, à ne pas trier : c'est l'ordre d'enregistrement des modèles. Il fixe
# l'ordre de définition des tables (`Base.metadata.tables`), que suit la suppression en cascade
# (`_cascade_delete_dependents`, core/models/base.py).
from . import (  # noqa: F401
    ref_ara, ref_are, ref_pacte_mission, ref_particular_mission, ref_weighting_coefficient,
    trmd_budget, teacher_grade_preference, course_teacher, specialty_group_config, student_grouping_constraint,
)
from . import service_planning, mef, teacher, course, student, subject, ref_grade, inline_columns  # noqa: F401
from . import trmd_synthesis, trmd_dotation, school, teacher_assignment_solver  # noqa: F401
from . import settings  # noqa: F401
