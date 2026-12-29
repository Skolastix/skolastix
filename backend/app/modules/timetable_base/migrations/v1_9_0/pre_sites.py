"""
Sites distants, lot 1 (spec.md BR-007) — avant les ajouts automatiques de colonnes :

- le mode d'évaluation des classes, commun à la demi-pension et aux sites distants, change de clé :
  `HALF_BOARD_EVALUATION_MODE` devient `CLASS_EVALUATION_MODE`, valeur conservée ;
- le nombre de déplacements inter-sites, prévu sur une contrainte de type `Site`
  (`resource_constraints.max_travel_trips_per_day`), disparaît : il se limite désormais par
  enseignant et par classe (`max_site_changes_per_day`, `max_site_changes_per_week`, ajoutés
  ensuite automatiquement). Aucun écran ne permettait de le saisir ; les éventuelles lignes de type
  `Site` sont supprimées avec la colonne.

La couleur des sites et les moments de changement des temps de trajet (valeur « anytime » par
défaut en base) sont de simples ajouts de colonnes, faits automatiquement.
"""
from sqlalchemy import inspect, text

from backend.app.core.modules.schema import drop_column

OLD_KEY, NEW_KEY = "HALF_BOARD_EVALUATION_MODE", "CLASS_EVALUATION_MODE"


def migrate(db, installed_version):
    connection = db.connection()
    tables = set(inspect(connection).get_table_names())
    if "system_settings" in tables:
        has_new = connection.execute(text("SELECT 1 FROM system_settings WHERE key = :key"), {"key": NEW_KEY}).first() is not None
        if has_new:
            connection.execute(text("DELETE FROM system_settings WHERE key = :key"), {"key": OLD_KEY})
        else:
            connection.execute(text("UPDATE system_settings SET key = :new WHERE key = :old"), {"new": NEW_KEY, "old": OLD_KEY})
    if "resource_constraints" in tables:
        connection.execute(text("DELETE FROM resource_constraints WHERE resource_type = 'Site'"))
        drop_column(connection, "resource_constraints", "max_travel_trips_per_day")
