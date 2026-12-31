"""
Correspondances d'import mémorisées (architecture.md § 29.K) : pour une ressource et un même en-tête
de fichier, la dernière correspondance colonne → champ qui a servi à un import réussi. L'assistant la
repropose au fichier suivant qui a les mêmes colonnes (un export mensuel d'un autre logiciel, par
exemple). Partagée par toute la base : une correspondance n'a rien de personnel.

Écrite par l'assistant d'import en mode système (mémoire technique, comme un cache) : aucun droit
particulier n'est demandé à l'utilisateur qui importe.
"""
import hashlib
import json
import re
import unicodedata

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base


def header_signature(header: list) -> str:
    """Empreinte d'un en-tête, insensible aux accents, à la casse et aux espaces."""
    def normalize(text) -> str:
        text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
        return re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha256("\x1f".join(normalize(column) for column in header).encode("utf-8")).hexdigest()


def _resource_title(resource: str) -> str:
    """Libellé lisible d'une ressource : le titre du premier écran qui la montre en liste (arbre des
    écrans assemblé, traduit), « Enseignants » pour `teachers` ; à défaut, son nom technique."""
    from backend.app.core.i18n import translate_detail
    from backend.app.core.modules.ui import assembled_ui, iter_panels

    def walk(nodes):
        for node in nodes or []:
            if not isinstance(node, dict):
                continue
            if any(p.get("resourceKey") == resource for p in iter_panels(node.get("panels"))):
                if node.get("title"):
                    return node["title"]
            found = walk(node.get("children"))
            if found:
                return found
        return None

    try:
        title = walk(assembled_ui())
    except Exception:  # noqa: BLE001 — arbre indisponible (tests sans modules, démarrage) : le nom technique suffit
        title = None
    return translate_detail(title) if title else resource


class DataImportMapping(Base):
    __tablename__ = "data_import_mappings"
    # Jamais dupliqué seul (architecture.md § 15.AM) : correspondance technique, une par fichier reconnu.
    __copyable__ = False
    _unique = [
        ("uq_data_import_mapping_resource_signature", ("resource", "signature"),
         N_("Une correspondance de colonnes est déjà enregistrée pour ce fichier sur cette liste.")),
    ]
    __exclusive_mode_exempt__ = True
    __importable__ = False

    id: Mapped[int] = mapped_column(primary_key=True)
    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True, info={"label": N_("Ressource")})
    signature: Mapped[str] = mapped_column(String(64), nullable=False, info={"label": N_("Empreinte de l'en-tête")})
    # Liste JSON alignée sur les colonnes du fichier : un chemin de champ, ou null (colonne ignorée).
    mapping: Mapped[str] = mapped_column(Text, nullable=False, default="[]", info={"label": N_("Correspondance (JSON)")})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : « Import : Enseignants » — la ressource importée,
        par le libellé de son écran s'il est connu, sinon son nom technique."""
        from backend.app.core.i18n import _
        return _("Import : {resource}", resource=_resource_title(self.resource)) if self.resource else str(self.id or "")

    def targets(self) -> list:
        try:
            value = json.loads(self.mapping or "[]")
        except ValueError:
            return []
        return value if isinstance(value, list) else []
