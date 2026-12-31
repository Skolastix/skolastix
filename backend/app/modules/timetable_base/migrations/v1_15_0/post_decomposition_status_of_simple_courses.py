"""
Statut de décomposition des cours simples (D7, specs/proposition_decomposition_cours.md) : un cours
simple de premier niveau à plusieurs professeurs, non déclaré en co-enseignement, passe à
« Non décomposé » (`UNVENTILATED`) ; tout autre cours sans enfant n'a pas de statut (NULL). Avant,
un cours simple n'en avait jamais — sauf la valeur par défaut posée en base par les insertions SQL
directes (jeu de démonstration), effacée ici aussi. Les cours composés ne changent pas.
"""
from sqlalchemy import inspect, text


def migrate(db, installed_version):
    connection = db.connection()
    if "courses" not in set(inspect(connection).get_table_names()):
        return
    simple = "NOT EXISTS (SELECT 1 FROM courses AS child WHERE child.parent_id = courses.id)"
    connection.execute(text(f"UPDATE courses SET decomposition_status = NULL, underventilated_resource_ids = NULL WHERE {simple}"))
    connection.execute(text(f"""
        UPDATE courses SET decomposition_status = 'UNVENTILATED'
        WHERE {simple} AND parent_id IS NULL AND is_co_teaching = :false
          AND (SELECT COUNT(*) FROM course_teachers WHERE course_teachers.course_id = courses.id) > 1
    """), {"false": False})
