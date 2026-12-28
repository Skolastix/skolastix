"""
Jeu de démonstration : import des fichiers STS-web et SIECLE par les assistants de l'application
eux-mêmes (`WizardStsImport`, `WizardElevesImport`), appelés comme le ferait le formulaire — même
chemin de code qu'un établissement réel, sans SQL brut.

Les deux informations que le flux STS ne porte pas et que l'assistant soumet à l'utilisateur à son
étape « Correspondances » sont tranchées ici :
- **le niveau d'un MEF** que l'assistant n'a pas su déduire de son libellé : tiré des quatre
  premiers chiffres du code MEF (`MEF_LEVEL_BY_PREFIX`) ;
- **la discipline d'une matière** qu'aucun enseignant ne porte : donnée par l'appelant
  (`subject_disciplines`, code matière → code de la discipline la plus proche).
"""
from __future__ import annotations

import base64
import re
from html import unescape
from pathlib import Path

from sqlalchemy.orm import Session

# Quatre premiers chiffres du code MEF → niveau de formation (RefGrade.name).
MEF_LEVEL_BY_PREFIX = {
    "1001": "6EME", "1011": "5EME", "1021": "4EME", "1031": "3EME",
    "2001": "2NDE", "2011": "1ERE", "2021": "TERMINALE",
}


def upload(path: Path) -> dict:
    """Valeur d'un champ `type: "binary"` telle que la produit le frontend (architecture.md § 15.Q)."""
    return {"filename": path.name, "mime_type": "text/xml", "data_base64": base64.b64encode(path.read_bytes()).decode("ascii")}


def upload_bytes(filename: str, content: bytes) -> dict:
    return {"filename": filename, "mime_type": "text/xml", "data_base64": base64.b64encode(content).decode("ascii")}


def _plain(html: str) -> str:
    return unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip())


def import_sts(db: Session, sts_file: dict, subject_disciplines: dict[str, str]) -> str:
    """Importe tout le flux `sts_emp` (établissement, disciplines, matières, MEF, enseignants,
    classes, groupes, services). Rend le bilan de l'assistant, en texte."""
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school_french.wizards.sts_import import WizardStsImport

    wizard = WizardStsImport(id=1)
    analysis = wizard.rpc_analyze(db, sts_file=sts_file)
    grades = {g.name: g.id for g in db.query(RefGrade)}
    for row in analysis["mef_rows"]:
        if not row.get("ref_grade_id"):
            row["ref_grade_id"] = grades[MEF_LEVEL_BY_PREFIX[row["code"][:4]]]
    for row in analysis["subject_rows"]:
        if not row.get("discipline_id") and not row.get("guessed_discipline_code"):
            row["guessed_discipline_code"] = subject_disciplines[row["code"]]
    flags = {f"import_{key}": True for key in ("school", "disciplines", "subjects", "mefs", "teachers", "divisions", "groups", "services")}
    result = wizard.rpc_import(db, sts_file=sts_file, mef_rows=analysis["mef_rows"], subject_rows=analysis["subject_rows"], **flags)
    return _plain(result["result_html"])


def import_siecle(db: Session, students_file: dict, parents_file: dict) -> str:
    """Importe élèves, options, responsables et rattachements SIECLE. Rend le bilan, en texte."""
    from backend.app.modules.base_school_french.wizards.eleves_import import WizardElevesImport

    result = WizardElevesImport(id=1).rpc_import(
        db, students_file=students_file, parents_file=parents_file,
        import_students=True, import_groups=True, import_options=True, import_responsables=True,
    )
    return _plain(result["result_html"])
