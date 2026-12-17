from . import models, reports  # noqa: F401
from backend.app.models.composition_mode import CompositionError

# Exceptions métier du module traduites en réponses HTTP (voir core/error_handlers.py).
HTTP_EXCEPTIONS = [(CompositionError, 400)]  # composition de cours invalide (models/composition_mode.py)
