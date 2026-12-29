"""
Texte mis en forme (specs/archive/proposition_texte_mis_en_forme.md) : les notes d'un projet
d'accompagnement passent d'un texte court (255 caractères) à une colonne RichText ; leur texte actuel
est converti en paragraphes.
"""
from backend.app.core.richtext import migrate_column_to_richtext


def migrate(db, installed_version):
    migrate_column_to_richtext(db.connection(), "student_accompaniment_projects", "notes")
