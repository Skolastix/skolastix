"""
Règles d'unicité déclaratives (audit d'architecture GEN-6 point 2, core/models/unique.py ;
architecture.md § 5.I) : les contrôles d'unicité écrits à la main (une requête avant chaque
écriture) deviennent des contraintes en base nommées — MEF et matière, MEF et classe, service MEF et
lien MEF/classe, identité d'un enseignant, ville, vœu de spécialité, responsable d'un élève,
rattachement d'un élève à une partie de classe.

La mise à niveau les crée d'elle-même avant ce script (core/modules/schema.py : index unique du même
nom), après avoir vérifié qu'aucune table n'a déjà de lignes en double ; s'il y en a, elle est
refusée et les liste (table, colonnes, identifiants), sans rien supprimer d'office.

Ce script retire ensuite les index de clé étrangère que ces contraintes rendent redondants : la
colonne en tête d'une contrainte d'unicité est déjà indexée par elle, et une base neuve ne crée pas
ces index (`models/base.py::_index_foreign_key`). Un second passage ne fait rien.
"""
from backend.app.core.modules.schema import drop_index_covered_by_unique

# Table → (index de clé étrangère devenu redondant, contrainte d'unicité qui le couvre).
COVERED_INDEXES = {
    "mef_services": ("ix_mef_services_mef_id", "uq_mef_services_mef_subject"),
    "mef_divisions": ("ix_mef_divisions_mef_id", "uq_mef_divisions_mef_division"),
    "services": ("ix_services_mef_service_id", "uq_services_mef_service_mef_division"),
    "student_specialty_choices": ("ix_student_specialty_choices_student_id", "uq_student_specialty_choices_student_subject"),
    "student_parent_links": ("ix_student_parent_links_student_id", "uq_student_parent_links_student_parent"),
    "student_class_part_links": ("ix_student_class_part_links_class_part_id", "uq_student_class_part_links_part_student_begin"),
}


def migrate(db, installed_version):
    connection = db.connection()
    for table, (index, unique) in COVERED_INDEXES.items():
        drop_index_covered_by_unique(connection, table, index, unique)
