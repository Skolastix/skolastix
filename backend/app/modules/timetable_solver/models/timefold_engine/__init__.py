"""Moteur Timefold (Java, par JPype), optionnel : moteur à part entière, avec la parité complète
des règles (décision du 2026-12-29, audit d'architecture MOD-3).

Il s'inscrit ici dans le registre unique des moteurs (engine_protocol.register_engine), pour
chaque domaine qu'il traite. Ce fichier n'importe RIEN de Timefold : le paquet `timefold` et sa JVM
ne sont chargés qu'au premier calcul qui choisit ce moteur. Le paquet .deb et la distribution
Windows n'embarquent pas ce dossier : Timefold n'y est alors pas inscrit du tout, et
`engine: timefold` est refusé au démarrage (engine_protocol.assert_engine_available).
"""
from backend.app.modules.timetable_solver.models.engine_protocol import (
    CLASSROOM_ASSIGNMENT,
    COURSE_PLACEMENT,
    register_engine,
)

_PACKAGE = __name__
# Cherché sans être chargé (importlib.util.find_spec) : la JVM ne démarre pas au démarrage du site.
_REQUIRES = ("timefold.solver",)

register_engine(COURSE_PLACEMENT, "timefold", f"{_PACKAGE}.course_placement_adapter:TIMEFOLD_COURSE_PLACEMENT", requires=_REQUIRES)
register_engine(CLASSROOM_ASSIGNMENT, "timefold", f"{_PACKAGE}.classroom_assignment_adapter:TIMEFOLD_CLASSROOM_ASSIGNMENT", requires=_REQUIRES)
