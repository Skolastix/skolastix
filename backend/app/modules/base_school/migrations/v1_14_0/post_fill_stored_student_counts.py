"""
Effectifs des classes et des liens MEF–classe devenus des champs calculés STOCKÉS
(core/models/stored.py, architecture.md § 5.I ; décision du 2026-12-30) :
`divisions.total_forecast_student_count`, `divisions.total_computed_student_count` et
`mef_divisions.computed_student_count`.

La mise à niveau crée d'elle-même les colonnes avant ce script (core/modules/schema.py), à zéro ; ce
script calcule leur valeur pour toutes les lignes, sans règle de lecture (mode système). Un second
passage ne réécrit rien.
"""
from backend.app.core.models.stored import recompute_stored_fields


def migrate(db, installed_version):
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import MefDivision

    recompute_stored_fields(db, [Division, MefDivision])
