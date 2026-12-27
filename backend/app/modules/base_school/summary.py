"""
Ce que le module base_school ajoute au résumé d'une base, pour le sélecteur de base (voir
core/database_summary.py) : ses établissements et son année scolaire.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.database_summary import register_database_summary


def summarize(db: Session, summary: dict) -> None:
    from backend.app.modules.base_school.models.settings import SCHOOL_YEAR

    rows = db.execute(text("SELECT id, name FROM schools ORDER BY id")).all()
    summary["schools"] = [{"id": row.id, "name": row.name} for row in rows]
    year = db.execute(text("SELECT value FROM system_settings WHERE key = :key"), {"key": SCHOOL_YEAR}).scalar()
    summary["school_year"] = year.strip() if year and year.strip().isdigit() else None


register_database_summary("base_school", summarize)
