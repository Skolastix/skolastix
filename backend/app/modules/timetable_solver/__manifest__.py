{
    "name": "timetable_solver",
    "label": "Calcul automatique de l'emploi du temps",
    "version": "1.1.1",
    "description": (
        "Moteurs de calcul (SolverForge, Timefold), placement automatique des cours, attribution "
        "des salles, optimisation, score et aide au placement. Sans lui, les cours se placent à la main."
    ),
    "depends": ["timetable_base"],
    # Dossier frontend/src/modules/timetable_solver/ : couche de progression, calcul dans le
    # navigateur (WebAssembly), aide au placement, score.
    "frontend_depends": ["timetable_solver"],
    "extracted_from": {"module": "timetable_base", "version": "1.4.0"},
}
