from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base
from backend.app.core.models.user import HasUserAccount
from backend.app.modules.base_school.models.document_language import HasDocumentLanguage, document_language_column
from backend.app.modules.base_school.models.gender import Gender, gender_field_info

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.core.models.user import User
    from backend.app.modules.base_school.models.ref_city import RefCity
    from backend.app.modules.base_school.models.ref_country import RefCountry
    from backend.app.modules.base_school.models.ref_job import RefJob
    from backend.app.modules.base_school.models.ref_title import RefTitle
    from backend.app.modules.base_school.models.student import StudentParentLink


class Parent(HasUserAccount, HasDocumentLanguage, Base):
    __tablename__ = "parents"

    id: Mapped[int] = mapped_column(primary_key=True)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom")})
    first_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Prénom")})
    gender: Mapped[Optional[str]] = mapped_column(Enum(Gender, name="gender_enum"), nullable=True, info=gender_field_info())
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Email")})
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, unique=True, info={"copy": False, "label": N_("Compte utilisateur")}
    )


    # État civil, même patron que Teacher/Student (NOM_USAGE -> last_name, NOM_DE_FAMILLE ->
    # birth_last_name), plus la civilité (LC_CIVILITE -> title_id) et la profession (CODE_PROFESSION
    # -> job_id), toutes deux alimentées dynamiquement à l'import quand elles sont fournies.
    birth_last_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Nom de naissance")})
    title_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_titles.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Civilité")})
    job_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_jobs.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Profession")})

    # Trois téléphones SIECLE (PERSONNE/TEL_PERSONNEL, TEL_PORTABLE, TEL_PROFESSIONNEL), là où le
    # modèle n'en portait qu'un : l'ancien champ `phone` est repris comme `mobile_phone` (le plus
    # généralement renseigné et le plus utile en contact direct), les deux autres sont neufs.
    mobile_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone portable")})
    personal_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone personnel")})
    professional_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone professionnel")})

    accepts_sms: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Accepte les SMS")})
    communication_by_address: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Communication par courrier")})

    # Adresse (ResponsablesAvecAdresses/ADRESSE), inline sur Parent plutôt qu'une table dédiée —
    # même choix que School/Teacher : SIECLE dédoublonne l'adresse entre responsables cohabitants
    # via ADRESSE_ID, ce que ce modèle ne reproduit pas (chaque Parent porte sa propre adresse,
    # potentiellement dupliquée pour un couple). address_department_code (CODE_DEPARTEMENT) est
    # propre à ce modèle, sans équivalent sur Teacher.
    address_line1: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 1)")})
    address_line2: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 2)")})
    address_line3: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 3)")})
    address_line4: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 4)")})
    address_zipcode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Code postal")})
    address_city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Ville")})
    address_country_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_countries.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Pays")})
    # Langue de ses documents (lot 11) : un rapport qui la déclare rédige sa page dans cette langue.
    document_language: Mapped[Optional[str]] = document_language_column()

    user: Mapped[Optional["User"]] = relationship("User", back_populates="parent", foreign_keys=[user_id])
    title: Mapped[Optional["RefTitle"]] = relationship("RefTitle", foreign_keys=[title_id])
    job: Mapped[Optional["RefJob"]] = relationship("RefJob", foreign_keys=[job_id])
    address_city: Mapped[Optional["RefCity"]] = relationship("RefCity", foreign_keys=[address_city_id])
    address_country: Mapped[Optional["RefCountry"]] = relationship("RefCountry", foreign_keys=[address_country_id])

    # Vue seule (voir StudentParentLink) : un responsable ne se rattache pas lui-même à un élève
    # depuis sa propre fiche, c'est Student.parent_links qui porte l'édition.
    student_links: Mapped[list["StudentParentLink"]] = relationship(
        "StudentParentLink", back_populates="parent", passive_deletes="all",
        info={
            "label": N_("Élèves rattachés"),
            "readOnly": True,
            "widget": "list_preview",
            "widgetParams": {
                "columns": [
                    {"key": "student_id", "label": N_("Élève")},
                    {"key": "relative_link_id", "label": N_("Lien de parenté"), "resource": "ref_relative_links"},
                    {"key": "legal_guardian_id", "label": N_("Responsabilité légale"), "resource": "ref_legal_guardians"},
                ],
                "listConfig": {"editableInline": False, "disableAdd": True, "disableDelete": True, "allowMultiSelect": False},
            },
        },
    )

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
