"""
Demi-pension : le mode d'évaluation des classes passe de l'établissement (`schools.
half_board_evaluation_mode`) à un paramètre système commun à toute la base, à côté du nouveau
paramètre « équilibrer automatiquement les services » (spec.md §0ter).

Le mode est recopié s'il était le même pour tous les établissements ; sinon, « Automatique », qui
s'évalue établissement par établissement. L'équilibrage est activé. La colonne est ensuite supprimée.
"""
from sqlalchemy import inspect, text

from backend.app.core.modules.schema import drop_column

_MODES = ("auto", "division", "students")


def migrate(db, installed_version):
    connection = db.connection()
    mode = "auto"
    if "half_board_evaluation_mode" in {c["name"] for c in inspect(connection).get_columns("schools")}:
        values = {row[0] for row in connection.execute(text("SELECT half_board_evaluation_mode FROM schools"))}
        if len(values) == 1 and next(iter(values)) in _MODES:
            mode = next(iter(values))
    for key, value in (("HALF_BOARD_EVALUATION_MODE", mode), ("HALF_BOARD_BALANCE", "true")):
        if connection.execute(text("SELECT 1 FROM system_settings WHERE key = :key"), {"key": key}).first() is None:
            connection.execute(text("INSERT INTO system_settings (key, value) VALUES (:key, :value)"), {"key": key, "value": value})
    drop_column(connection, "schools", "half_board_evaluation_mode")
