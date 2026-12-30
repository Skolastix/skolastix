from . import wizards  # noqa: F401
# Les ressources du tableau de bord (models/timetable_quality.py) ; le reste de models/ est importé
# à l'usage (voir models/__init__.py).
from . import models  # noqa: F401
from backend.app.modules.timetable_solver.models.engine_protocol import HeatmapUnavailableError

# Exceptions métier du module traduites en réponses HTTP (voir core/error_handlers.py).
HTTP_EXCEPTIONS = [(HeatmapUnavailableError, 500)]  # aide au placement impossible (cause au journal)
