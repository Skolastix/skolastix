"""Moteur SolverForge (Rust, liaison Python `klepsydrix_solver_py`), moteur par défaut.

Il s'inscrit ici dans le registre unique des moteurs (engine_protocol.register_engine, audit
d'architecture MOD-3), pour chaque domaine qu'il traite. Rien n'est chargé à l'inscription : les
adaptateurs (et la bibliothèque Rust) le sont au premier calcul qui choisit ce moteur.
"""
from backend.app.modules.timetable_solver.models.engine_protocol import (
    CLASSROOM_ASSIGNMENT,
    COURSE_PLACEMENT,
    register_engine,
)

_PACKAGE = __name__
_REQUIRES = ("klepsydrix_solver_py",)

register_engine(COURSE_PLACEMENT, "solverforge", f"{_PACKAGE}.course_placement_adapter:SOLVERFORGE_COURSE_PLACEMENT", requires=_REQUIRES)
register_engine(CLASSROOM_ASSIGNMENT, "solverforge", f"{_PACKAGE}.classroom_assignment_adapter:SOLVERFORGE_CLASSROOM_ASSIGNMENT", requires=_REQUIRES)
