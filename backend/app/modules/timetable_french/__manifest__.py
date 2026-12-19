{
    "name": "timetable_french",
    "label": "Remontée vers STS-web",
    "version": "1.0.0",
    "description": (
        "Audit et export de l'emploi du temps vers STS-web : exclusions de la remontée (matière, "
        "classe, service, cours), conformité des modalités et pondérations à la nomenclature "
        "nationale, modalités de cours de cette nomenclature."
    ),
    "depends": ["timetable_preparation", "base_school_french"],
    "python_depends": ["xmlschema"],
    "extracted_from": {"module": "timetable_base", "version": "1.1.0"},
}
