# Manifeste du module (voir core/modules/manifest.py, specs/architecture.md § 28.B).
{
    "name": "base_school",
    "label": "Établissement",
    "version": "1.17.0",
    "description": (
        "L'établissement et ce dont toute application scolaire a besoin, emploi du temps ou non : "
        "matières et disciplines, enseignants, personnels, élèves et responsables, classes, "
        "parties de classe et groupes, formations (MEF), services (qui enseigne quoi à qui), "
        "périodes, vacances et nomenclatures générales."
    ),
    "depends": [],
    # Dossier frontend/src/modules/base_school/ : calendrier des périodes (panneau de module).
    "frontend_depends": ["base_school"],
    "extracted_from": {"module": "timetable_base", "version": "1.5.0"},
}
