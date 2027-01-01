{
    "name": "timetable_base",
    "label": "Emploi du temps",
    "version": "1.15.0",
    "description": (
        "L'emploi du temps : cours, grille horaire et placement à la main, salles, matériels, "
        "alternances, vœux et contraintes, impression des emplois du temps."
    ),
    "depends": ["base_school"],
    # Dossier frontend/src/modules/timetable_base/ : grille d'emploi du temps, saisie des vœux,
    # Fiche T, placement à la main.
    "frontend_depends": ["timetable_base"],
}
