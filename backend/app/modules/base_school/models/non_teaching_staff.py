from typing import TYPE_CHECKING, Optional

from sqlalchemy import JSON, Boolean, Enum, ForeignKey, Integer, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base
from backend.app.core.models.user import HasUserAccount
from backend.app.modules.base_school.models.document_language import HasDocumentLanguage, document_language_column
from backend.app.modules.base_school.models.gender import Gender, gender_field_info

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.core.models.user import User


class NonTeachingStaff(HasUserAccount, HasDocumentLanguage, Base):
    __tablename__ = "non_teaching_staffs"
    # Recherche par nom dans un filtre (access_control._name_search_clause, architecture.md § 15.AO) :
    # pas de colonne `name`, le nom d'usage est calculé.
    _rec_names_search = ["last_name", "first_name"]

    # Impression PDF (voir architecture.md §22, reports/timetable.py) — voir Teacher pour le
    # commentaire complet, même patron mutualisé sur les 7 ressources liées à un cours.
    # Action « Imprimer l'emploi du temps » : ajoutée par le module timetable_base.

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Prénom"), "placeholder": N_("ex: Jean")})
    last_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom de famille"), "placeholder": N_("ex: Dupont")})
    gender: Mapped[Optional[str]] = mapped_column(Enum(Gender, name="gender_enum"), nullable=True, info=gender_field_info())
    role: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Rôle / Fonction"), "placeholder": N_("ex: AESH")})
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    # Photo, comme celle de l'enseignant (teacher.py::photo) : valeur générique {filename,
    # mime_type, data_base64}, widget « image » ; montrée en avatar par many2one_avatar (ex. les
    # accompagnants d'un projet d'accompagnement). Pas copiée avec la fiche.
    photo: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"copy": False, "label": N_("Photo"), "type": "binary", "widget": "image"})
    photo_diffusion_authorized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false(),
        info={"copy": False, "label": N_("Autorisation de diffuser la photo")},
    )
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, unique=True, info={"copy": False, "label": N_("Compte utilisateur")})
    # Langue de ses documents (lot 11) : un rapport qui la déclare rédige sa page dans cette langue.
    document_language: Mapped[Optional[str]] = document_language_column()

    user: Mapped[Optional["User"]] = relationship("User", back_populates="non_teaching_staff", foreign_keys=[user_id])

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
