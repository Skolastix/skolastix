"""
Commentaire d'un aménagement (`student_course_adjustments.comment`) : texte court (255 caractères)
devenu texte long, saisi sur plusieurs lignes (spec.md, StudentCourseAdjustment).
"""
from backend.app.core.modules.schema import widen_to_text


def migrate(db, installed_version):
    widen_to_text(db.connection(), "student_course_adjustments", "comment")
