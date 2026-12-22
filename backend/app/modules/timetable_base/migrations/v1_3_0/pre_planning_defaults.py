"""
Lot 5 : les colonnes obligatoires passées dans le module timetable_preparation reçoivent une valeur
par défaut en base (la même que leur défaut applicatif), pour qu'on puisse encore créer services,
gabarits, enseignants et matières si ce module est retiré (specs/archive/plan_modularite.md § 6.2).
"""
from backend.app.core.modules.schema import set_server_default

DEFAULTS = [
    ("mef_services", "weekly_duration_full_class_minutes", "'0'"),
    ("mef_services", "weekly_duration_reduced_minutes", "'0'"),
    ("mef_services", "weekly_duration_split_minutes", "'0'"),
    ("mef_services", "reduced_group_student_count", "'0'"),
    ("services", "teachers_locked", "false"),
    ("services", "weekly_duration_full_class_minutes", "'0'"),
    ("services", "weekly_duration_reduced_minutes", "'0'"),
    ("services", "weekly_duration_split_minutes", "'0'"),
    ("subjects", "is_etp", "true"),
    ("teacher_disciplines", "duration_minutes", "'0'"),
    ("teachers", "is_temporary_support", "false"),
    ("teachers", "max_hsa_duration_minutes", "'120'"),
]


def migrate(db, installed_version):
    connection = db.connection()
    for table, column, default in DEFAULTS:
        if connection.dialect.name == "sqlite" and default in ("true", "false"):
            default = "1" if default == "true" else "0"
        set_server_default(connection, table, column, default)
