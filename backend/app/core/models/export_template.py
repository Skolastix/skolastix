"""
Modèles d'export enregistrés (architecture.md § 29.K) : un choix de colonnes (chemins `champ/sous-champ`)
pour une ressource, réutilisable depuis la fenêtre d'export. Même patron que `CustomFilter` (filtres
enregistrés) : un propriétaire injecté par le serveur, partageable avec les autres comptes.

Droits (core/security.json) : le groupe « Export de données » lit ses modèles et ceux partagés, et ne
crée, modifie ou supprime que les siens ; Consultation lit les siens et ceux partagés.
"""
import json
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.core.models.user import User


class ExportTemplate(Base):
    __tablename__ = "export_templates"
    _unique = [
        ("uq_export_template_user_resource_name", ("user_id", "resource", "name"),
         N_("Vous avez déjà un modèle d'export de ce nom pour cette liste.")),
    ]
    # Préférence d'affichage, orthogonale aux données que le mode exclusif protège (même
    # raisonnement que CustomFilter).
    __exclusive_mode_exempt__ = True
    # Un modèle d'export n'a pas de sens à importer d'un tableur.
    __importable__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, info={"copy": mark_as_copy, "label": N_("Nom du modèle d'export")})
    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True, info={"label": N_("Ressource")})
    # Liste JSON des chemins exportés, dans l'ordre des colonnes (ex. ["last_name", "school_id/name"]).
    field_paths: Mapped[str] = mapped_column(Text, nullable=False, default="[]", info={"label": N_("Colonnes (JSON)")})
    import_compatible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(),
                                                    info={"label": N_("Compatible import")})
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(),
                                            info={"label": N_("Partagé")})
    # Propriétaire (voir CustomFilter.user_id : nullable en base, invariant vérifié par _validate_owner,
    # injecté par create() et jamais réassigné).
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True,
        info={"label": N_("Propriétaire"), "readOnly": True},
    )
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])

    @property
    def display_name(self) -> str:
        return self.name

    @classmethod
    def create(cls, db: Session, vals: dict):
        # Anti-usurpation, comme CustomFilter : le propriétaire est l'utilisateur de la requête.
        user_id = getattr(db, "skolastix_user_id", None)
        if user_id is not None:
            vals["user_id"] = user_id
        return super().create(db, vals)

    def update(self, db: Session, vals: dict):
        vals.pop("user_id", None)
        return super().update(db, vals)

    def paths(self) -> list[str]:
        try:
            value = json.loads(self.field_paths or "[]")
        except ValueError:
            return []
        return [path for path in value if isinstance(path, str)] if isinstance(value, list) else []

    @constrains()
    def _validate_owner(self, db: Session):
        if self.user_id is None:
            raise ValueError(_("Un modèle d'export doit avoir un propriétaire."))

    @constrains("resource", "field_paths")
    def _validate_paths(self, db: Session):
        from backend.app.core.api.generic import MODEL_MAP
        from backend.app.core.data_exchange.fields import resolve_path

        model = MODEL_MAP.get(self.resource)
        if model is None:
            raise ValueError(_("« {resource} » n'est pas une ressource connue.", resource=self.resource))
        try:
            value = json.loads(self.field_paths or "[]")
        except ValueError:
            raise ValueError(_("Colonnes du modèle d'export illisibles (liste JSON attendue)."))
        if not isinstance(value, list) or not value or not all(isinstance(path, str) for path in value):
            raise ValueError(_("Un modèle d'export doit contenir au moins une colonne."))
        for path in value:
            resolve_path(model, path)  # ValueError au message affichable
