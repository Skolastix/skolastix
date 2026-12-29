"""
Types de calcul serveur : du `job_kind` enregistré en base aux phases à exécuter (voir
architecture.md §9.J).

Une demande en base ne porte que des données (`job_kind`, `job_params` en JSON) : le moteur, sa
`TerminationPolicy` et la fonction de mutation d'un pipeline sont rebâtis ici, au moment du calcul,
par le processus qui calcule. Chaque fichier d'entrée garde son propre registre de moteurs
(engine_protocol.py) ; ce registre-ci ne fait que pointer vers leurs constructeurs de phases, par
chemin, pour ne rien importer de plus que le type demandé (et aucune JVM tant que Timefold n'est pas
choisi).
"""
import importlib
import os

_BUILDERS = {
    "COURSE_PLACEMENT":
        "backend.app.modules.timetable_solver.models.course_placement_solver:build_course_placement_phases",
    "CLASSROOM_ASSIGNMENT":
        "backend.app.modules.timetable_solver.models.classroom_assignment_solver:build_classroom_assignment_phases",
    "OPTIMIZE_COURSE_PLACEMENT":
        "backend.app.modules.timetable_solver.models.optimize_pipeline_solver:build_optimize_pipeline_phases",
}

# Types de calcul factices de la suite de tests (tests/executor_test_kinds.py) : des « moteurs » qui
# attendent, plantent ou suivent un script, pour éprouver la file, l'arrêt et les processus de calcul
# sans vrai calcul. Reconnus seulement quand la suite les active (variable d'environnement, héritée
# par les processus que les tests démarrent) : jamais en service.
_TEST_BUILDERS = {
    "TEST_SCRIPTED": "backend.app.modules.timetable_solver.tests.executor_test_kinds:build_scripted_phases",
}


def _builder_path(kind: str) -> str:
    if kind in _BUILDERS:
        return _BUILDERS[kind]
    if kind in _TEST_BUILDERS and os.environ.get("SKOLASTIX_TEST_JOB_KINDS") == "1":
        return _TEST_BUILDERS[kind]
    raise ValueError(f"Type de calcul inconnu : {kind!r}")


def build_phases(kind: str, params: dict) -> list:
    module_name, _, attr = _builder_path(kind).partition(":")
    return getattr(importlib.import_module(module_name), attr)(params)


def total_steps(kind: str, params: dict) -> int:
    """Nombre de phases d'une demande, sans rien construire (affiché dès la mise en file : « 1/2 »).
    Deux pour le pipeline d'optimisation quand il réattribue aussi les salles, et pour le placement
    d'une sélection en gel souple (passe stricte, puis passe souple si elle reste nécessaire)."""
    if kind == "OPTIMIZE_COURSE_PLACEMENT" and params.get("replace_rooms_with_groups"):
        return 2
    if kind == "COURSE_PLACEMENT" and params.get("course_ids") is not None and params.get("soft_freeze"):
        return 2
    return int(params.get("total_steps", 1)) if kind in _TEST_BUILDERS else 1
