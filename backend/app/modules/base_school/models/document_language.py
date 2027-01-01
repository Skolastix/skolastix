"""
Langue pour les documents (lot 11 — specs/archive/plan_modularite.md § 5.8, architecture.md § 28.O).

Chaque personne (enseignant, personnel, élève, responsable) peut recevoir ses documents dans sa
langue : un rapport qui déclare `language_field="document_language"` (voir reports/base.py) rédige la
page de cette personne dans cette langue, quelle que soit celle de l'utilisateur qui imprime. Vide :
langue de l'utilisateur qui imprime.

Partagé par les quatre modèles de personnes, comme `gender_field_info` : un seul endroit où changer
le libellé, les choix ou le contrôle.
"""
from typing import TYPE_CHECKING, Optional

from sqlalchemy import String
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.app.core.i18n import LANGUAGES, N_, _
from backend.app.core.models.base import constrains


def _language_options() -> list[dict]:
    # Chaque langue sous son propre nom (« English », jamais « Anglais ») : celui que reconnaît la
    # personne concernée. Ces noms ne figurent dans aucun catalogue : ils ne sont pas traduits.
    return [{"value": code, "label": name} for code, name in LANGUAGES.items()]


def document_language_column():
    """Colonne `document_language` d'un modèle de personne (facultative)."""
    return mapped_column(String(5), nullable=True, info={
        "label": N_("Langue pour les documents"),
        "type": "select",
        "options": _language_options,
    })


class HasDocumentLanguage:
    """Contrôle de la langue pour les documents. À déclarer avant `Base`, comme `HasUserAccount`."""

    if TYPE_CHECKING:
        # Colonne déclarée par chaque modèle de personne (`document_language_column()`) ; nommée
        # ici pour mypy seulement.
        document_language: Mapped[Optional[str]]

    @constrains("document_language")
    def _check_document_language(self, db: Session):
        if self.document_language and self.document_language not in LANGUAGES:
            raise ValueError(_(
                "Langue pour les documents non proposée : « {language} ».", language=self.document_language,
            ))
