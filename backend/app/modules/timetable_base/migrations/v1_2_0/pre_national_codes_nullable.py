"""
Lot 4 : les codes nationaux passent dans le module base_school_french, qui les exige toujours, mais
la colonne doit pouvoir rester vide si ce module est retiré (specs/archive/plan_modularite.md § 6.2).
"""
from backend.app.core.modules.schema import relax_not_null

COLUMNS = [("schools", "uai"), ("subjects", "code_nomenclature"), ("mefs", "code_national")]


def migrate(db, installed_version):
    connection = db.connection()
    for table, column in COLUMNS:
        relax_not_null(connection, table, column)
