"""
Classe d'un lien entre parties de classe (`class_part_links.division_id`, lot 5 de
proposition_pre_rentree.md) : la mise à niveau crée la colonne, vide, avant ce script
(core/modules/schema.py) ; ce script la remplit d'après la partition de la première partie du lien
(les deux parties d'un lien sont de la même classe). Un second passage ne réécrit rien.
"""
from sqlalchemy import text


def migrate(db, installed_version):
    db.execute(text(
        "UPDATE class_part_links SET division_id = ("
        " SELECT partitions.division_id FROM class_parts"
        " JOIN partitions ON partitions.id = class_parts.partition_id"
        " WHERE class_parts.id = class_part_links.class_part_a_id"
        ") WHERE division_id IS NULL"
    ))
