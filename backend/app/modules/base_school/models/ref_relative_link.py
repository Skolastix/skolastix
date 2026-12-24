from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


class RefRelativeLink(Base):
    """Lien de parenté entre un responsable et un élève (SIECLE `CODE_PARENTE`). Table
    volontairement vide au départ : la nomenclature n'est pas fermée, l'import crée la ligne
    manquante plutôt que de perdre l'information."""

    __tablename__ = "ref_relative_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Lien de parenté")})
