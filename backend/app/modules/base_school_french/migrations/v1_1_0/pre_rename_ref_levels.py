"""
Version 1.1.0 : `RefLevel` devient `RefTeacherRank` (specs/archive/plan_modularite.md § 6.3). Il contient les grades
de carrière d'un enseignant (Classe normale, Hors classe…), pas les niveaux scolaires (`RefGrade`).

| Avant | Après |
|---|---|
| table `ref_levels` | `ref_teacher_ranks` |
| `teachers.level_id`, `level_entry_date` | `rank_id`, `rank_entry_date` |

Joué AVANT les ajouts automatiques (phase `pre_`) : sinon ils créeraient une table et des colonnes
vides sous les nouveaux noms avant le renommage, qui échouerait. Les droits et les filtres
enregistrés qui citent l'ancien objet sont mis à jour ; les libellés à l'écran ne changent pas.
"""
from sqlalchemy import inspect, text


def migrate(db, installed_version):
    connection = db.connection()
    tables = set(inspect(connection).get_table_names())
    if "ref_levels" in tables and "ref_teacher_ranks" not in tables:
        # Les index gardent leur nom lors d'un renommage de table : on retire les anciens, les
        # ajouts automatiques recréent ceux du modèle sous leur nouveau nom.
        for index in ("ix_ref_levels_id", "ix_ref_levels_code"):
            connection.execute(text(f'DROP INDEX IF EXISTS "{index}"'))
        connection.execute(text('ALTER TABLE "ref_levels" RENAME TO "ref_teacher_ranks"'))
    teacher_columns = {column["name"] for column in inspect(connection).get_columns("teachers")}
    for old, new in (("level_id", "rank_id"), ("level_entry_date", "rank_entry_date")):
        if old in teacher_columns and new not in teacher_columns:
            connection.execute(text(f'ALTER TABLE "teachers" RENAME COLUMN "{old}" TO "{new}"'))
    connection.execute(text("UPDATE ir_model_access SET model = 'ref_teacher_ranks' WHERE model = 'ref_levels'"))
    connection.execute(text("UPDATE custom_filters SET resource = 'ref_teacher_ranks' WHERE resource = 'ref_levels'"))
    for old, new in (('"level_id"', '"rank_id"'), ('"level_entry_date"', '"rank_entry_date"'), ('"level.', '"rank.')):
        connection.execute(
            text("UPDATE custom_filters SET domain = REPLACE(domain, :old, :new) WHERE resource = 'teachers'"),
            {"old": old, "new": new},
        )
