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

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base


def header_signature(header: list) -> str:
    """Empreinte d'un en-tête, insensible aux accents, à la casse et aux espaces."""
    def normalize(text) -> str:
        text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
        return re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha256("\x1f".join(normalize(column) for column in header).encode("utf-8")).hexdigest()


class DataImportMapping(Base):
    __tablename__ = "data_import_mappings"
    # Jamais dupliqué seul (architecture.md § 15.AM) : correspondance technique, une par fichier reconnu.
    __copyable__ = False
    __table_args__ = (UniqueConstraint("resource", "signature", name="uq_data_import_mapping_resource_signature"),)
    __exclusive_mode_exempt__ = True
    __importable__ = False

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True, info={"label": N_("Ressource")})
    signature: Mapped[str] = mapped_column(String(64), nullable=False, info={"label": N_("Empreinte de l'en-tête")})
    # Liste JSON alignée sur les colonnes du fichier : un chemin de champ, ou null (colonne ignorée).
    mapping: Mapped[str] = mapped_column(Text, nullable=False, default="[]", info={"label": N_("Correspondance (JSON)")})

    def targets(self) -> list:
        try:
            value = json.loads(self.mapping or "[]")
        except ValueError:
            return []
        return value if isinstance(value, list) else []
