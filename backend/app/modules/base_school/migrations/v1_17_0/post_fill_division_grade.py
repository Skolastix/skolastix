"""
Niveau d'une classe (`divisions.ref_grade_id`, 2026-12-31) : lien calculé STOCKÉ (core/models/stored.py,
architecture.md § 5.I), le niveau de ses MEF quand ils sont tous du même niveau. La mise à niveau crée
la colonne, vide, avant ce script (core/modules/schema.py) ; ce script calcule sa valeur pour toutes
les classes, sans règle de lecture (mode système). Un second passage ne réécrit rien.
"""
from backend.app.core.models.stored import recompute_stored_fields


def migrate(db, installed_version):
    from backend.app.modules.base_school.models.division import Division

    recompute_stored_fields(db, [Division])
