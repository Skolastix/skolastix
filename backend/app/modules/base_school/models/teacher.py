from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String, Boolean, Date, JSON, ForeignKey, Table, true as sa_true, Enum
from sqlalchemy.orm import relationship, Session
from backend.app.modules.base_school.models.gender import Gender, gender_field_info
from backend.app.core.models.base import Base, related_field, constrains, onchange, exposed, mark_as_copy
from backend.app.core.models.user import HasUserAccount
from backend.app.core.i18n import _, N_
from backend.app.modules.base_school.models.document_language import HasDocumentLanguage, document_language_column

teacher_subjects = Table(
    "teacher_subjects",
    Base.metadata,
    Column("teacher_id", Integer, ForeignKey("teachers.id", ondelete="CASCADE"), primary_key=True),
    Column("subject_id", Integer, ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True),
)


class Teacher(HasUserAccount, HasDocumentLanguage, Base):
    __tablename__ = "teachers"
    # Recherche par nom dans un filtre (access_control._name_search_clause, architecture.md § 15.AO) :
    # pas de colonne `name`, le nom d'usage est calculé.
    _rec_names_search = ["last_name", "first_name", "code"]

    # Action « Imprimer l'emploi du temps » : ajoutée par le module timetable_base.

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, unique=True, info={"copy": False, "label": N_("Compte utilisateur")})
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code Enseignant"), "placeholder": N_("ex: T1")})
    first_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Prénom"), "placeholder": N_("ex: Marc")})
    last_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom de famille"), "placeholder": N_("ex: Dupont")})

    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement Principal")})
    # preferred_subject_id, preferred_classroom_id : ajoutés par le module timetable_base.

    # --- État civil ---
    title_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_titles.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Civilité")})
    gender: Mapped[Optional[str]] = mapped_column(Enum(Gender, name="gender_enum"), nullable=True, info=gender_field_info())
    birth_last_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Nom de naissance")})
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"copy": False, "label": N_("Date de naissance")})
    birth_city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Ville de naissance")})
    # Valeur générique {filename, mime_type, data_base64} — voir architecture.md, champ binaire
    # générique. widget="image" sélectionne l'aperçu dédié plutôt que le widget par défaut
    # (Télécharger/Effacer/Parcourir), qui reste le comportement de tout autre champ binaire.
    photo: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"copy": False, "label": N_("Photo"), "type": "binary", "widget": "image"})
    photo_diffusion_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Autorisation de diffuser la photo")})

    # --- Coordonnées ---
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Téléphone")})
    phone_diffusion_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Autorisation de diffuser le n° de téléphone")})
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Email")})
    email_diffusion_authorized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Autorisation de diffuser l'adresse email")})
    address_line1: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 1)")})
    address_line2: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 2)")})
    address_line3: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 3)")})
    address_line4: Mapped[Optional[str]] = mapped_column(String(150), nullable=True, info={"label": N_("Adresse (ligne 4)")})
    # Champ texte libre, ne pointe vers aucune table : sert uniquement à filtrer dynamiquement les
    # options d'address_city_id (voir ui.json, dynamicOptionsFilter, architecture.md §15.R).
    address_zipcode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, info={"label": N_("Code postal")})
    address_city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Ville")})
    address_country_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_countries.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Pays")})

    is_board_member: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, info={"label": N_("Membre du conseil d'administration")})
    # Langue de ses documents (lot 11) : un rapport qui la déclare rédige sa page dans cette langue.
    document_language: Mapped[Optional[str]] = document_language_column()




    # Relations de navigation
    user: Mapped[Optional["User"]] = relationship("User", back_populates="teacher", foreign_keys=[user_id])
    school: Mapped[Optional["School"]] = relationship("School")
    # Noter que l'association avec les sessions se fait via session_teachers (Many-to-Many)
    subjects: Mapped[list["Subject"]] = relationship("Subject", secondary=teacher_subjects, info={"label": N_("Matières enseignées")})

    title: Mapped[Optional["RefTitle"]] = relationship("RefTitle", foreign_keys=[title_id])
    birth_city: Mapped[Optional["RefCity"]] = relationship("RefCity", foreign_keys=[birth_city_id])
    address_city: Mapped[Optional["RefCity"]] = relationship("RefCity", foreign_keys=[address_city_id])
    address_country: Mapped[Optional["RefCountry"]] = relationship("RefCountry", foreign_keys=[address_country_id])

    # required_field=True : un enseignant doit toujours être rattaché à au moins une discipline
    # (évite une ligne "Sans discipline" dans le TRMD) — bloque la soumission du formulaire tant
    # que la collection est vide (voir GenericForm.vue). Garde-fou définitif côté backend :
    # TeacherDiscipline.delete() (voir plus bas).
    # PAS la clé "required" : réservée par JSON-Schema/OpenAPI au niveau de l'objet PARENT (liste
    # des clés obligatoires du payload, voir schema.required dans App.vue) — un booléen "required"
    # sur le schéma d'UNE propriété fait planter la génération OpenAPI (Pydantic ValidationError
    # sur OpenAPI.components.schemas.*.properties.discipline_line_ids.required : "Input should be
    # a valid list"). D'où cette clé dédiée, non réservée — générique, pas spécifique aux
    # relations/collections : App.vue la fusionne directement dans le même `required` frontend que
    # les champs scalaires classiques, donc utilisable sur n'importe quel type de champ.
    discipline_lines: Mapped[list["TeacherDiscipline"]] = relationship("TeacherDiscipline", back_populates="teacher", passive_deletes="all", info={"copy": True, "label": N_("Lignes Discipline"), "required_field": True})

    @constrains("last_name", "first_name", "birth_date")
    def _check_identity_unique(self, db: Session):
        if not self.birth_date:
            return
        existing = db.query(Teacher).filter(
            Teacher.last_name == self.last_name,
            Teacher.first_name == self.first_name,
            Teacher.birth_date == self.birth_date,
            Teacher.id != (self.id or 0),
        ).first()
        if existing:
            raise ValueError(_("Un enseignant avec le même nom, prénom et date de naissance existe déjà."))

    @onchange("address_city_id")
    def _onchange_address_city(self, db: Session):
        if not self.address_city_id:
            self.address_country_id = None
            return
        from backend.app.modules.base_school.models.ref_city import RefCity
        city = db.query(RefCity).filter(RefCity.id == self.address_city_id).first()
        self.address_country_id = city.country_id if city else None

    # Limites horaires (max_hours_per_day…), tirées de ResourceConstraint : ajoutées par le module
    # timetable_base.

    @property
    def display_name(self) -> str:
        if self.first_name:
            return f"{self.first_name} {self.last_name}"
        return self.last_name

    # --- Champs calculés pour le TRMD (volet D) ---
    #
    # Contexte ambiant : trmd_synthesis.py pose `db.filter_discipline_id = <id>` avant de lire ces
    # propriétés (try/finally, même idiome que db._weekly_duration_sync_service_id, voir
    # architecture.md §15.G) pour restreindre leur calcul à une discipline précise. Sans contexte
    # actif (ex: une liste Teacher normale), filter_discipline_id est absent et ces propriétés
    # retombent sur "aucun filtre" = somme totale du professeur.

    # --- HSA/sous-service réels (voir teacher-assignment-proposal.md §6) ---
    #
    # Calculées à la demande, jamais stockées : elles dépendent de Course (via course_teachers)
    # et des lignes ARA/ARE/CSD/discipline, qui vivent toutes sur d'autres tables — rien ne
    # déclencherait leur recalcul si elles étaient stockées sur Teacher (éditer un Course ou une
    # ligne ARA ne déclenche aucune @constrains() ici). Portée volontairement GLOBALE (pas de
    # contexte db.filter_discipline_id positionné) : contrairement à discipline_duration_minutes
    # et consorts ci-dessus, ces trois propriétés totalisent toutes les disciplines du professeur.






class TeacherDiscipline(Base):
    __tablename__ = "teacher_disciplines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False)
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Discipline")})

    teacher: Mapped["Teacher"] = relationship("Teacher", back_populates="discipline_lines")
    discipline: Mapped["Discipline"] = relationship("Discipline")

    def delete(self, db: Session):
        """
        Garantie backend (garde-fou définitif, imparable même hors IHM) qu'un Teacher reste
        toujours rattaché à au moins une discipline — voir architecture.md section 15.H pour le
        principe similaire côté MefDivision. Ne bloque pas la création d'un Teacher sans ligne
        (impossible à empêcher transactionnellement, le panneau détail crée les lignes après
        coup) : seule la suppression de la DERNIÈRE ligne restante, alors que le Teacher lui-même
        survit, est refusée — complétée côté IHM par le flag `required` sur
        `Teacher.discipline_lines` (voir OwnedRelationField.vue). Ne s'applique PAS quand la
        ligne est supprimée en cascade par la suppression du Teacher lui-même (CRUDMixin
        pose `_via_crud_mixin_delete` sur le Teacher avant de cascader vers ses dépendants,
        voir base.py::_cascade_delete_dependents) — sinon un Teacher ne pourrait plus jamais
        être supprimé du tout.
        """
        if getattr(self.teacher, "_via_crud_mixin_delete", False):
            return super().delete(db)
        sibling_count = db.query(TeacherDiscipline).filter(
            TeacherDiscipline.teacher_id == self.teacher_id,
            TeacherDiscipline.id != self.id,
        ).count()
        if sibling_count == 0:
            raise ValueError(_("Impossible de supprimer la dernière discipline d'un enseignant : un enseignant doit toujours être rattaché à au moins une discipline."))
        return super().delete(db)






