"""
Anomalies de la remontée vers STS-web, lisibles par l'API générique (architecture.md § 28.Q).

Modèle virtuel : une ligne par anomalie que `sts_audit.audit()` trouve pour chaque établissement de
la base, recalculées à chaque lecture — rien n'est stocké. Il sert l'écran « Contrôle de la remontée
STS-web » et le point à traiter du tableau de bord ; l'export continue d'appeler `audit()` lui-même.
"""
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.i18n import N_
from backend.app.core.models.base import TransientModel
from backend.app.modules.timetable_french.models.sts_audit import BLOCKING, WARNING, audit


def slice_transient(rows: list, domain: Optional[dict], limit: Optional[int], offset: Optional[int]) -> list:
    """Filtre simple (égalité, liste = IN) puis pagination, comme l'API générique les transmet."""
    for key, value in (domain or {}).items():
        wanted = value if isinstance(value, list) else [value]
        rows = [row for row in rows if getattr(row, key, None) in wanted]
    start = offset or 0
    return rows[start:start + limit] if limit else rows[start:]


class StsAuditLine(TransientModel):
    __tablename__ = "sts_audit_lines"

    _fields = ["id", "school_id", "severity", "code", "message", "label", "resource", "record_id"]
    _field_info = {
        "school_id": {"label": N_("Établissement"), "resource": "schools", "type": "select", "readOnly": True},
        "severity": {"label": N_("Gravité"), "type": "select", "readOnly": True, "options": [
            {"value": BLOCKING, "label": N_("Bloquant")}, {"value": WARNING, "label": N_("Avertissement")},
        ]},
        "code": {"label": N_("Contrôle"), "type": "text", "readOnly": True},
        "message": {"label": N_("Anomalie"), "type": "text", "readOnly": True},
        "label": {"label": N_("Objet en cause"), "type": "text", "readOnly": True},
        "resource": {"label": N_("Ressource"), "type": "text", "readOnly": True, "hidden": True},
        "record_id": {"label": N_("Identifiant"), "type": "number", "readOnly": True, "hidden": True},
    }

    def __init__(self, **values):
        for name in self._fields:
            setattr(self, name, values.get(name))

    @classmethod
    def read(cls, db: Session, domain: Optional[dict] = None, limit: Optional[int] = None, offset: Optional[int] = None):
        from backend.app.modules.base_school.models.school import School

        rows: list = []
        for school in db.query(School).order_by(School.id).all():
            for anomaly in audit(db, school):
                rows.append(cls(
                    id=len(rows) + 1, school_id=school.id, severity=anomaly["severity"], code=anomaly["code"],
                    message=anomaly["message"], label=anomaly["label"], resource=anomaly["resource"],
                    record_id=anomaly["record_id"],
                ))
        return slice_transient(rows, domain, limit, offset)
