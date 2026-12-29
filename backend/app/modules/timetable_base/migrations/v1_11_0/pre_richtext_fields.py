"""
Texte mis en forme (specs/archive/proposition_texte_mis_en_forme.md) : le commentaire d'un aménagement et le
mémo d'un cours deviennent des colonnes RichText ; leur texte actuel est converti en paragraphes.
"""
from backend.app.core.richtext import migrate_column_to_richtext


def migrate(db, installed_version):
    connection = db.connection()
    migrate_column_to_richtext(connection, "student_course_adjustments", "comment")
    migrate_column_to_richtext(connection, "courses", "memo")
