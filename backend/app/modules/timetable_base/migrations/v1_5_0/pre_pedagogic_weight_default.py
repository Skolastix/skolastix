"""
Lot 8 : `Subject.pedagogic_weight`, obligatoire, passe de l'objet `Subject` (désormais dans
base_school) à une extension de timetable_base. Il reçoit une valeur par défaut en base, la même que
son défaut applicatif, pour qu'on puisse encore créer une matière sans ce module
(specs/archive/plan_modularite.md § 6.2, même principe que la version 1.3.0).

Le module base_school, extrait de celui-ci en 1.5.0, est inscrit sans installation : ses tables
existent déjà (voir core/modules/upgrade.py, modules extraits).
"""
from backend.app.core.modules.schema import set_server_default


def migrate(db, installed_version):
    set_server_default(db.connection(), "subjects", "pedagogic_weight", "'1.0'")
