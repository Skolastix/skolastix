"""
Ordre des niveaux (`ref_grades.sequence`, 2026-12-31) : la mise à niveau crée la colonne, à 0, avant ce
script (core/modules/schema.py) ; ce script range les niveaux existants dans leur ordre de création —
celui du référentiel livré, 6EME → TERMINALE —, de dix en dix. Un second passage ne réécrit rien : seuls
les niveaux encore sans rang (0) sont numérotés, après le plus haut rang déjà posé.
"""
from sqlalchemy import text


def migrate(db, installed_version):
    highest = db.execute(text("SELECT COALESCE(MAX(sequence), 0) FROM ref_grades")).scalar() or 0
    unranked = db.execute(text("SELECT id FROM ref_grades WHERE sequence = 0 ORDER BY id")).scalars().all()
    for rank, grade_id in enumerate(unranked, start=1):
        db.execute(text("UPDATE ref_grades SET sequence = :sequence WHERE id = :id"),
                   {"sequence": highest + 10 * rank, "id": grade_id})
