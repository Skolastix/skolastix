{
    "name": "timetable_base",
    "label": "Emploi du temps",
    "version": "1.5.0",
    "description": (
        "Bloc provisoire : tout ce qui n'est pas encore détaché en module (établissement, "
        "personnes, classes, cours, grille, préparation de la rentrée…). Il se réduit au fil des "
        "lots du chantier de modularité, jusqu'à ne plus contenir que l'emploi du temps."
    ),
    "depends": ["base_school"],
    # Dossier frontend/src/modules/timetable_base/ : grille d'emploi du temps, saisie des vœux,
    # Fiche T, placement à la main.
    "frontend_depends": ["timetable_base"],
}
