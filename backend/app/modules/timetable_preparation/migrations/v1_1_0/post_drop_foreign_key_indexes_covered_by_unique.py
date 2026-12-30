"""
Règles d'unicité déclaratives (audit d'architecture GEN-6 point 2, core/models/unique.py ;
architecture.md § 5.I) : les contrôles d'unicité écrits à la main des répartitions d'un service et
des seuils des groupes de spécialité deviennent des contraintes en base nommées.

La mise à niveau les crée d'elle-même avant ce script (core/modules/schema.py : index unique du même
nom), après avoir vérifié qu'aucune table n'a déjà de lignes en double ; s'il y en a, elle est
refusée et les liste, sans rien supprimer d'office. Ce script retire ensuite les index de clé
étrangère que ces contraintes rendent redondants (voir base_school 1.13.0). Un second passage ne
fait rien.
"""
from backend.app.core.modules.schema import drop_index_covered_by_unique

# Table → (index de clé étrangère devenu redondant, contrainte d'unicité qui le couvre).
COVERED_INDEXES = {
    "service_repartitions": (
        "ix_service_repartitions_service_id", "uq_service_repartitions_service_periodicity_group_duration",
    ),
    "specialty_group_configs": ("ix_specialty_group_configs_subject_id", "uq_specialty_group_configs_subject_grade"),
}


def migrate(db, installed_version):
    connection = db.connection()
    for table, (index, unique) in COVERED_INDEXES.items():
        drop_index_covered_by_unique(connection, table, index, unique)
