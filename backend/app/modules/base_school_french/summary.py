"""
Ce que le module base_school_french ajoute au résumé d'une base (voir core/database_summary.py) :
le code UAI de chaque établissement, lu après base_school qui a posé la liste.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.database_summary import register_database_summary


def summarize(db: Session, summary: dict) -> None:
    codes = {row.id: row.uai for row in db.execute(text("SELECT id, uai FROM schools")).all()}
    for school in summary.get("schools", []):
        school["uai"] = codes.get(school["id"])


register_database_summary("base_school_french", summarize)
