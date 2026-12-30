"""
Lignes de contraintes orphelines (audit d'architecture GEN-6 point 3) : la ligne
`resource_constraints` d'un enseignant ou d'une classe n'était pas supprimée avec lui (elle n'a pas
de clé étrangère : elle est reliée par type et identifiant). Sous SQLite, qui réattribue
l'identifiant le plus haut une fois libéré, la ressource créée ensuite en héritait. Le mixin
`HasResourceConstraint` la supprime désormais avec sa ressource ; cette migration retire les
orphelines déjà présentes, et les doublons d'une même ressource (la plus ancienne ligne est gardée,
celle que lisait l'ancienne propriété `constraint_record`).

Une ligne orpheline dont l'identifiant a DÉJÀ été réattribué n'est pas reconnaissable : elle est
devenue celle de la nouvelle ressource, qui garde ces valeurs.
"""
from sqlalchemy import text

# Type de ressource → table de la ressource (types gérés par HasResourceConstraint).
RESOURCE_TABLES = {"Teacher": "teachers", "Division": "divisions"}


def migrate(db, installed_version):
    connection = db.connection()
    for resource_type, table in RESOURCE_TABLES.items():
        connection.execute(text(
            f"DELETE FROM resource_constraints WHERE resource_type = :type "
            f"AND resource_id NOT IN (SELECT id FROM {table})"
        ), {"type": resource_type})
        connection.execute(text(
            "DELETE FROM resource_constraints WHERE resource_type = :type AND id NOT IN ("
            "SELECT MIN(id) FROM resource_constraints WHERE resource_type = :type GROUP BY resource_id)"
        ), {"type": resource_type})
