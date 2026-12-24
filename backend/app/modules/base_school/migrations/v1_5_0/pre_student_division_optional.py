"""
Élève sans classe (spec.md §6ter) : `students.division_id` devient facultatif, et supprimer une
classe ne supprime plus ses élèves (`ON DELETE SET NULL` au lieu de `CASCADE`) — ils redeviennent
« sans classe ». Script `pre_` : la table est modifiée avant les ajouts automatiques du schéma.
"""
from backend.app.core.modules.schema import relax_not_null, set_foreign_key_ondelete


def migrate(db, installed_version):
    connection = db.connection()
    relax_not_null(connection, "students", "division_id")
    set_foreign_key_ondelete(connection, "students", "division_id", "SET NULL")
