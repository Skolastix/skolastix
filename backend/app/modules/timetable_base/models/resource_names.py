"""
Nom d'une ressource désignée par un couple (type, identifiant) — `resource_type` vaut le nom de la
classe (« Teacher », « Division », « Classroom », « NonTeachingStaff », « Course ») — pour les noms
d'usage des vœux et des contraintes de ressource (architecture.md § 15.AN).
"""
from typing import Optional

from sqlalchemy.orm import object_session


def resource_display_name(record, resource_type: Optional[str], resource_id: Optional[int]) -> str:
    """Nom d'usage de la ressource visée ; vide si elle est introuvable (supprimée, type inconnu)."""
    session = object_session(record)
    if session is None or not resource_type or resource_id is None:
        return ""
    from backend.app.core.models.base import Base
    model = Base.registry._class_registry.get(resource_type)
    # Une classe mappée (le registre range aussi des marqueurs de noms ambigus, sans table).
    if not isinstance(model, type) or not hasattr(model, "__table__"):
        return ""
    target = session.get(model, resource_id)
    return target.display_name if target is not None else ""
