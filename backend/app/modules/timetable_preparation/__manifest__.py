{
    "name": "timetable_preparation",
    "label": "Préparation de la rentrée",
    "version": "1.0.0",
    "description": (
        "Horaires des services (durées, répartitions, alignements, pondération), TRMD et volumes "
        "horaires annexes des enseignants, génération des cours, affectation des enseignants, "
        "groupes de spécialité et répartition des élèves dans les classes."
    ),
    "depends": ["timetable_base"],
    "python_depends": ["networkx"],
    "extracted_from": {"module": "timetable_base", "version": "1.3.0"},
}
