# ruff: noqa: I001
# Ordre des imports voulu, à ne pas trier : c'est l'ordre d'enregistrement des modèles. Il fixe
# l'ordre de définition des tables (`Base.metadata.tables`), que suit la suppression en cascade
# (`_cascade_delete_dependents`, core/models/base.py), et l'ordre de déclaration des paramètres
# système (`system_settings` avant `half_board` : ordre de la page Réglages).
"""
Modèles du module `timetable_base`. Chaque fichier est importé explicitement — rien n'est découvert
automatiquement (un test vérifie qu'aucun fichier qui définit un modèle, une extension, un
assistant ou un rapport n'est oublié).
"""
from . import ref_classroom_type, classroom, material, week_calendar, alternation, modality, site  # noqa: F401
from . import timeslot, grid_day_settings, course, course_classroom_requirement, preference, constraint  # noqa: F401
from . import classroom_closure  # noqa: F401  (table de fermeture de l'arbre des salles, pas un modèle)
from . import composition_mode  # noqa: F401
from . import system_settings  # noqa: F401  (paramètres système du module : déclarations et contrôles)
from . import student_course_adjustment, student_timetable, accompaniment  # noqa: F401  (élèves détachés, emploi du temps effectif, AESH)
from . import half_board  # noqa: F401  (demi-pension : services et mode d'évaluation, BR-006)
# Attributs de l'emploi du temps ajoutés aux objets de base_school (extensions)
from . import school, subject, family, teacher, non_teaching_staff, division, group, student  # noqa: F401
