"""
Modèles et assistants du bloc provisoire. Leur code vit encore dans `backend/app/models/` : il
rejoindra ce dossier quand les blocs seront séparés (plan_modularite.md, lot 8). Chaque fichier y
est importé explicitement — rien n'est découvert automatiquement (un test vérifie qu'aucun fichier
qui définit un modèle, une extension, un assistant ou un rapport n'est oublié).
"""
from backend.app.models import access  # noqa: F401
from backend.app.models import alternation  # noqa: F401
from backend.app.models import classroom  # noqa: F401
from backend.app.models import classroom_closure  # noqa: F401
from backend.app.models import composition_mode  # noqa: F401
from backend.app.models import constraint  # noqa: F401
from backend.app.models import course  # noqa: F401
from backend.app.models import course_classroom_requirement  # noqa: F401
from backend.app.models import custom_filter  # noqa: F401
from backend.app.models import discipline  # noqa: F401
from backend.app.models import division  # noqa: F401
from backend.app.models import family  # noqa: F401
from backend.app.models import gender  # noqa: F401
from backend.app.models import grid_day_settings  # noqa: F401
from backend.app.models import group  # noqa: F401
from backend.app.models import holidays  # noqa: F401
from backend.app.models import material  # noqa: F401
from backend.app.models import mef  # noqa: F401
from backend.app.models import modality  # noqa: F401
from backend.app.models import non_teaching_staff  # noqa: F401
from backend.app.models import parent  # noqa: F401
from backend.app.models import password_reset_token  # noqa: F401
from backend.app.models import period  # noqa: F401
from backend.app.models import period_type  # noqa: F401
from backend.app.models import preference  # noqa: F401
from backend.app.models import ref_accompaniment_project_type  # noqa: F401
from backend.app.models import ref_city  # noqa: F401
from backend.app.models import ref_classroom_type  # noqa: F401
from backend.app.models import ref_country  # noqa: F401
from backend.app.models import ref_exit_reason  # noqa: F401
from backend.app.models import ref_external_school  # noqa: F401
from backend.app.models import ref_grade  # noqa: F401
from backend.app.models import ref_job  # noqa: F401
from backend.app.models import ref_legal_guardian  # noqa: F401
from backend.app.models import ref_regime  # noqa: F401
from backend.app.models import ref_relative_link  # noqa: F401
from backend.app.models import ref_title  # noqa: F401
from backend.app.models import school  # noqa: F401
from backend.app.models import service  # noqa: F401
from backend.app.models import site  # noqa: F401
from backend.app.models import student  # noqa: F401
from backend.app.models import subject  # noqa: F401
from backend.app.models import system_setting  # noqa: F401
from backend.app.models import teacher  # noqa: F401
from backend.app.models import timeslot  # noqa: F401
from backend.app.models import user  # noqa: F401
from backend.app.models import week_calendar  # noqa: F401
from backend.app.models import wizard_classroom_assignment  # noqa: F401
from backend.app.models import wizard_course_placement  # noqa: F401
from backend.app.models import wizard_grid_settings  # noqa: F401
from backend.app.models import wizard_optimize_timetable  # noqa: F401
