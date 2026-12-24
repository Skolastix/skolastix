"""
Version 1.2.0 : élèves détachés et aménagements d'emploi du temps (spec.md, section du même nom).

- les dispositifs ULIS et PPS « portent un emploi du temps aménagé » (nouvelle colonne de
  base_school, ajoutée à faux par les ajouts automatiques) ;
- le type UPE2A, qui manquait, est ajouté.

Les lignes de cette nomenclature sont la propriété de l'établissement (`"update": false`) : une mise
à niveau ne recharge pas le fichier, d'où ce script. Joué APRÈS les ajouts automatiques (phase
`post_`), quand la colonne existe. Un établissement qui aurait déjà créé un code UPE2A le garde tel
quel ; seul son indicateur est positionné.
"""
from sqlalchemy import text

_ADJUSTED_CODES = ("ULIS", "PPS", "UPE2A")


def migrate(db, installed_version):
    connection = db.connection()
    exists = connection.execute(text("SELECT 1 FROM ref_accompaniment_project_types WHERE code = 'UPE2A'")).first()
    if not exists:
        connection.execute(text(
            "INSERT INTO ref_accompaniment_project_types (code, name, has_timetable_adjustment) "
            "VALUES ('UPE2A', 'Unité Pédagogique pour Élèves Allophones Arrivants', :flag)"
        ), {"flag": True})
    for code in _ADJUSTED_CODES:
        connection.execute(
            text("UPDATE ref_accompaniment_project_types SET has_timetable_adjustment = :flag WHERE code = :code"),
            {"flag": True, "code": code},
        )
