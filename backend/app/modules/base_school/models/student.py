from datetime import date
from typing import TYPE_CHECKING, Optional

from sqlalchemy import JSON, Boolean, Date, Enum, ForeignKey, Integer, String
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains
from backend.app.core.models.user import HasUserAccount
from backend.app.core.richtext import RichText
from backend.app.modules.base_school.models.document_language import HasDocumentLanguage, document_language_column
from backend.app.modules.base_school.models.gender import Gender, gender_field_info

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.core.models.user import User
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.group import ClassPart
    from backend.app.modules.base_school.models.mef import Mef
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.parent import Parent
    from backend.app.modules.base_school.models.ref_accompaniment_project_type import RefAccompanimentProjectType
    from backend.app.modules.base_school.models.ref_city import RefCity
    from backend.app.modules.base_school.models.ref_exit_reason import RefExitReason
    from backend.app.modules.base_school.models.ref_external_school import RefExternalSchool
    from backend.app.modules.base_school.models.ref_legal_guardian import RefLegalGuardian
    from backend.app.modules.base_school.models.ref_regime import RefRegime
    from backend.app.modules.base_school.models.ref_relative_link import RefRelativeLink
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher


class Student(HasUserAccount, HasDocumentLanguage, Base):
    __tablename__ = "students"
    # Recherche par nom dans un filtre (access_control._name_search_clause, architecture.md § 15.AO) :
    # pas de colonne `name`, le nom d'usage est calculé.
    _rec_names_search = ["last_name", "first_name"]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Prénom")})
    last_name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom")})
    gender: Mapped[Optional[Gender]] = mapped_column(Enum(Gender, name="gender_enum"), nullable=True, info=gender_field_info())
    # Facultative : à la pré-rentrée, un élève est connu (importé de SIECLE avec son MEF) avant
    # d'être affecté à une classe par l'assistant « Affecter les élèves aux classes » (spec.md §6ter,
    # « Élève sans classe »). Supprimer une classe rend ses élèves « sans classe » (SET NULL) au
    # lieu de les supprimer avec elle.
    division_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("divisions.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Division")})
    mef_id: Mapped[int] = mapped_column(Integer, ForeignKey("mefs.id", ondelete="CASCADE"), nullable=False, info={"label": N_("MEF")})
    # many2one_avatar : la photo du tuteur devant son nom (widgets/registry.ts).
    tutor_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Tuteur"), "widget": "many2one_avatar"})
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, unique=True, info={"copy": False, "label": N_("Compte utilisateur")})


    # État civil, même patron que Teacher (NOM_USAGE -> last_name, NOM_DE_FAMILLE -> birth_last_name)
    birth_last_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Nom de naissance")})
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de naissance")})
    birth_city_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_cities.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Ville de naissance")})
    # Photo d'identité, comme celle de l'enseignant (teacher.py::photo) : valeur générique
    # {filename, mime_type, data_base64}, aperçu et prise de vue par le widget « image » ; montrée
    # en avatar par le widget many2one_avatar (ex. Parent.student_links). Pas copiée avec la fiche.
    photo: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True, info={"copy": False, "label": N_("Photo"), "type": "binary", "widget": "image"})
    photo_diffusion_authorized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa_false(),
        info={"copy": False, "label": N_("Autorisation de diffuser la photo")},
    )

    doublement: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Redoublant")})
    regime_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_regimes.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Régime")})
    # Jours où l'élève déjeune habituellement à la cantine (spec.md §6ter, BR-006 règle 2) : vide =
    # tous les jours où un service est ouvert (forfait « toutes journées »). SIECLE ne les exporte
    # pas : saisis ici, au besoin en modification groupée.
    half_board_days: Mapped[Optional[list]] = mapped_column(JSON, nullable=True, info={
        "label": N_("Jours de demi-pension"), "type": "multiselect", "python_type": lambda: Optional[list[int]],
        "options": [{"value": d, "label": label} for d, label in (
            (1, N_("Lundi")), (2, N_("Mardi")), (3, N_("Mercredi")), (4, N_("Jeudi")),
            (5, N_("Vendredi")), (6, N_("Samedi")), (7, N_("Dimanche")))],
        "help": N_("Vide : tous les jours où un service de demi-pension est ouvert. Sans effet pour un externe."),
    })


    # Scolarité : DATE_ENTREE/DATE_SORTIE/CODE_MOTIF_SORTIE. `exit_reason_id` n'a de sens que si une
    # sortie est actée (readOnlyExpr côté IHM) — voir _check_exit_date_after_entry_date.
    entry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date d'entrée")})
    exit_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de sortie")})
    exit_reason_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ref_exit_reasons.id", ondelete="SET NULL"), nullable=True,
        info={"label": N_("Motif de sortie"), "readOnlyExpr": [["exit_date", "=", False]]},
    )

    # Scolarité l'an dernier (SCOLARITE_AN_DERNIER) : CODE_STRUCTURE n'a pas de référentiel propre
    # (c'est un libellé de classe dans un autre établissement, jamais réutilisé ailleurs) et reste
    # en texte libre ; l'établissement d'origine, lui, est un référentiel partagé (RefExternalSchool).
    last_year_level: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Classe l'an dernier")})
    last_year_school_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_external_schools.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Établissement l'an dernier")})
    # Langue de ses documents (lot 11) : un rapport qui la déclare rédige sa page dans cette langue.
    document_language: Mapped[Optional[str]] = document_language_column()

    # Relations de navigation
    division: Mapped[Optional["Division"]] = relationship("Division", back_populates="students")
    mef: Mapped[Optional["Mef"]] = relationship("Mef")
    tutor: Mapped[Optional["Teacher"]] = relationship("Teacher", foreign_keys=[tutor_id])
    user: Mapped[Optional["User"]] = relationship("User", back_populates="student", foreign_keys=[user_id])
    birth_city: Mapped[Optional["RefCity"]] = relationship("RefCity", foreign_keys=[birth_city_id])
    regime: Mapped[Optional["RefRegime"]] = relationship("RefRegime")
    exit_reason: Mapped[Optional["RefExitReason"]] = relationship("RefExitReason")
    last_year_school: Mapped[Optional["RefExternalSchool"]] = relationship("RefExternalSchool")
    # Parties de classe ACTUELLES (lien ouvert, end_date NULL) — relation SQL en lecture seule
    # (viewonly), filtrée via StudentClassPartLink, mais avec le MÊME nom et la MÊME forme que
    # l'ancien Many-to-Many `student_class_parts` qu'elle remplace : tout le reste de l'application
    # (solveur, roster de cours, moteur de droits — voir access_control.py, le chemin pointé
    # `class_parts.students.user_id` est l'exemple canonique de son propre docstring) continue de
    # lire `Student.class_parts`/`ClassPart.students` sans rien savoir de l'historique. L'édition,
    # elle, passe exclusivement par `class_part_links` ci-dessous.
    class_parts: Mapped[list["ClassPart"]] = relationship(
        "ClassPart",
        secondary="student_class_part_links",
        primaryjoin="and_(Student.id == StudentClassPartLink.student_id, StudentClassPartLink.end_date.is_(None))",
        secondaryjoin="StudentClassPartLink.class_part_id == ClassPart.id",
        viewonly=True,
        info={"label": N_("Parties de classe"), "readOnly": True},
    )
    # Historique complet et éditable (voir StudentClassPartLink) : plusieurs lignes possibles pour
    # le même ClassPart, un élève pouvant le quitter puis y revenir.
    class_part_links: Mapped[list["StudentClassPartLink"]] = relationship(
        "StudentClassPartLink", back_populates="student", passive_deletes="all", order_by="StudentClassPartLink.begin_date",
        info={"copy": True,
            "label": N_("Parties de classe"),
            "widgetParams": {
                "columns": [
                    {"key": "class_part_id", "label": N_("Partie de classe")},
                    {"key": "begin_date", "label": N_("Date de début")},
                    {"key": "end_date", "label": N_("Date de fin")},
                ],
            },
        },
    )
    specialty_choices: Mapped[list["StudentSpecialtyChoice"]] = relationship(
        "StudentSpecialtyChoice", back_populates="student", passive_deletes="all", order_by="StudentSpecialtyChoice.rank",
        info={
            "label": N_("Vœux de spécialité et options"),
            "widgetParams": {
                # Le rang (ordre de préférence, NUM_OPTION de SIECLE) est une donnée : la poignée
                # range les vœux, leur position écrit le rang (archive/proposition_widgets_relationnels.md,
                # § 3.6).
                "createText": N_("Ajouter un vœu"),
                "columns": [
                    {"key": "rank", "label": N_("Rang"), "widget": "handle"},
                    {"key": "subject_id", "label": N_("Matière")},
                ],
            },
        },
    )
    accompaniment_projects: Mapped[list["StudentAccompanimentProject"]] = relationship(
        "StudentAccompanimentProject", back_populates="student", passive_deletes="all", order_by="StudentAccompanimentProject.start_date",
        info={
            "label": N_("Projets d'accompagnement"),
            "widgetParams": {
                # Le projet le plus récent en tête (`default_order` d'Odoo).
                "defaultOrder": "start_date desc",
                "createText": N_("Ajouter un projet"),
                "columns": [
                    {"key": "project_type_id", "label": N_("Dispositif")},
                    {"key": "start_date", "label": N_("Date de début")},
                    {"key": "end_date", "label": N_("Date de fin")},
                    {"key": "notes", "label": N_("Notes")},
                ],
            },
        },
    )
    # Côté élève : liste éditable des responsables rattachés (remplace les anciens parent1_id/
    # parent2_id, plafonnés à deux — voir StudentParentLink). Côté parent (Parent.student_links),
    # la même table est exposée en lecture seule : un responsable ne se rattache pas lui-même à un
    # élève depuis sa propre fiche.
    parent_links: Mapped[list["StudentParentLink"]] = relationship(
        "StudentParentLink", back_populates="student", passive_deletes="all",
        info={"copy": True,
            "label": N_("Responsables"),
            "widgetParams": {
                "createText": N_("Ajouter un responsable"),
                "columns": [
                    # Un responsable créé depuis la fiche de l'élève (« Créer et modifier… ») prend
                    # son nom de famille (`context` d'Odoo, utils/fieldExpressions.ts).
                    {"key": "parent_id", "label": N_("Responsable"), "context": {"default_last_name": {"field": "parent.last_name"}}},
                    {"key": "relative_link_id", "label": N_("Lien de parenté"), "resource": "ref_relative_links"},
                    {"key": "legal_guardian_id", "label": N_("Responsabilité légale"), "resource": "ref_legal_guardians"},
                    {"key": "is_contact", "label": N_("Contact")},
                    # Proposées dans le choix des colonnes, masquées au départ.
                    {"key": "responsibility_level", "label": N_("Niveau de responsabilité"), "optional": "hide"},
                    {"key": "pays_school_fees", "label": N_("Paie les frais scolaires"), "optional": "hide"},
                    {"key": "is_financially_responsible", "label": N_("Responsable financier"), "optional": "hide"},
                    {"key": "receives_financial_aid", "label": N_("Perçoit les aides financières"), "optional": "hide"},
                ],
            },
        },
    )

    @constrains()
    def _check_student_mef_matches_division(self, db: Session):
        """Le MEF de l'élève doit être l'un de ceux de sa classe — sans classe, seul le MEF compte."""
        if self.division_id is None:
            return
        from backend.app.modules.base_school.models.mef import MefDivision
        linked = db.query(MefDivision).filter(
            MefDivision.division_id == self.division_id,
            MefDivision.mef_id == self.mef_id
        ).first()
        if not linked:
            raise ValueError(_("Le MEF de l'élève {first_name} {last_name} doit être l'un des MEF liés à sa division.", first_name=self.first_name, last_name=self.last_name))

    @constrains("division_id")
    def _close_class_part_links_outside_division(self, db: Session):
        """
        Un élève n'appartient qu'à des parties de SA classe (StudentClassPartLink.
        _check_coherence_when_active). Quand sa classe change ou est vidée, ses rattachements encore
        ouverts à des parties d'une autre classe prennent donc fin : clos la veille s'ils avaient
        déjà commencé (l'historique reste), supprimés s'ils ne commençaient qu'aujourd'hui ou plus
        tard (ils n'ont jamais eu cours). Cascade en mode système, comme toute contrainte.
        """
        from datetime import timedelta

        from backend.app.modules.base_school.models.group import ClassPart, Partition
        today = date.today()
        open_links = db.query(StudentClassPartLink).join(ClassPart, ClassPart.id == StudentClassPartLink.class_part_id).filter(
            StudentClassPartLink.student_id == self.id,
            StudentClassPartLink.end_date.is_(None),
        )
        if self.division_id is not None:
            # La classe d'une partie est celle de sa partition. `ClassPart.division_id` est un champ
            # lié (une propriété Python, pas une colonne) : comparé sur la classe, il valait `True`
            # et le filtre ne filtrait rien (bogue relevé par mypy, 2026-12-31).
            open_links = open_links.join(Partition, Partition.id == ClassPart.partition_id).filter(
                Partition.division_id != self.division_id,
            )
        for link in open_links.all():
            if link.begin_date >= today:
                link.delete(db)
            else:
                link.update(db, {"end_date": today - timedelta(days=1)})

    @constrains("entry_date", "exit_date")
    def _check_exit_date_after_entry_date(self, db: Session):
        if self.entry_date and self.exit_date and self.exit_date < self.entry_date:
            raise ValueError(_("La date de sortie doit être postérieure ou égale à la date d'entrée."))

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class StudentSpecialtyChoice(Base):
    """
    Enseignement électif d'un élève : matière (`subject_id`) classée par rang de préférence, avec
    sa modalité d'élection (SIECLE `OPTIONS_ELEVE` : NUM_OPTION -> rank, CODE_MATIERE -> subject_id,
    CODE_MODALITE_ELECT -> election_method_id). Ne porte PAS que les spécialités de la réforme du
    lycée malgré son nom — historique, gardé pour ne pas renommer une table déjà en usage — mais
    aussi bien une LV2 de collège qu'une option facultative : SIECLE élit des options à tous les
    niveaux, pas seulement en série générale de lycée.

    Le plafond de rangs (RefGrade.specialty_choice_limit, via Mef.ref_grade) ne s'applique donc
    qu'aux matières RÉELLEMENT marquées Subject.is_specialty=True (voir
    _check_specialty_count_within_grade_limit) : une LV2 ou une option facultative ne consomme pas
    ce quota.
    """
    __tablename__ = "student_specialty_choices"
    # Jamais dupliqué seul (architecture.md § 15.AM) : un seul vœu par spécialité et par élève.
    __copyable__ = False
    _unique = [
        ("uq_student_specialty_choices_student_subject", ("student_id", "subject_id"),
         N_("Cet élève a déjà un vœu pour cette spécialité.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Élève"), "widget": "many2one_avatar"})
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Matière")})
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1, info={"label": N_("Rang"), "min": 1, "max": 10})

    student: Mapped["Student"] = relationship("Student", back_populates="specialty_choices")
    subject: Mapped["Subject"] = relationship("Subject")

    @constrains()
    def _check_specialty_count_within_grade_limit(self, db: Session):
        from backend.app.modules.base_school.models.subject import Subject
        subject = db.get(Subject, self.subject_id)
        if not subject or not subject.is_specialty:
            return  # pas une matière de spécialité : aucun plafond à vérifier
        limit = self.student.mef.ref_grade.specialty_choice_limit if self.student and self.student.mef and self.student.mef.ref_grade else None
        if not limit:
            raise ValueError(_("Le niveau de cet élève n'est pas configuré pour les enseignements de spécialité (RefGrade.specialty_choice_limit non défini)."))
        count = db.query(StudentSpecialtyChoice).join(Subject).filter(
            StudentSpecialtyChoice.student_id == self.student_id,
            Subject.is_specialty.is_(True),
            StudentSpecialtyChoice.id != (self.id or 0),
        ).count() + 1
        if count > limit:
            raise ValueError(_("L'élève a déjà {limit} vœu(x) de spécialité, le plafond pour son niveau.", limit=limit))



class StudentAccompanimentProject(Base):
    """
    Dispositif d'accompagnement personnalisé d'un élève (PPRE, PAP, PPS, PAI, ULIS...) — utilisé
    comme critère de répartition par le wizard d'affectation aux classes (Pré-rentrée), au même
    titre que les scores d'assiduité/résultats/comportement. Un élève suivi par plusieurs
    dispositifs à la fois est représenté par plusieurs lignes, pas par un champ multi-valué —
    même logique que StudentSpecialtyChoice ci-dessus.
    """
    __tablename__ = "student_accompaniment_projects"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("project_type", "student")

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Élève"), "widget": "many2one_avatar"})
    project_type_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_accompaniment_project_types.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Dispositif")})
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de début")})
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de fin")})
    # Texte mis en forme (RichText, migration base_school 1.10.0 ; texte court de 255 caractères avant).
    notes: Mapped[Optional[str]] = mapped_column(RichText, nullable=True, info={"label": N_("Notes")})
    # Durée hebdomadaire d'accompagnement humain notifiée par la MDPH (AESH) — comparée aux heures
    # réellement accompagnées par le module emploi du temps (spec.md, « Accompagnants (AESH) »).
    notified_accompaniment_minutes: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True,
        info={"label": N_("Heures d'accompagnement notifiées"), "type": "duration", "max": 2400, "help": N_("Durée hebdomadaire d'aide humaine de la notification MDPH.")},
    )

    student: Mapped["Student"] = relationship("Student", back_populates="accompaniment_projects")
    project_type: Mapped["RefAccompanimentProjectType"] = relationship("RefAccompanimentProjectType")
    # Accompagnants (AESH) du projet, datés : un changement d'accompagnant clôt un lien et en ouvre
    # un autre, sans clore le projet (dont les dates viennent de la notification MDPH).
    staff_links: Mapped[list["StudentAccompanimentStaffLink"]] = relationship(
        "StudentAccompanimentStaffLink", back_populates="project", passive_deletes="all",
        order_by="StudentAccompanimentStaffLink.begin_date",
        info={"copy": True,
            "label": N_("Accompagnants"),
            "help": N_("Dates vides : celles du projet. Plusieurs accompagnants peuvent être actifs en même temps."),
            "widgetParams": {
                "columns": [
                    {"key": "non_teaching_staff_id", "label": N_("Accompagnant"), "widget": "many2one_avatar"},
                    {"key": "begin_date", "label": N_("Date de début")},
                    {"key": "end_date", "label": N_("Date de fin")},
                ],
            },
        },
    )

    # --- Dates qui suivent le projet (spec.md, § « Dates qui suivent le projet ») -------------

    def _period_dependents(self) -> list:
        """Lignes datées qui suivent la période du projet : (préfixe, lignes, peut_détacher,
        libellé). Étendu par le module emploi du temps (lignes d'emploi du temps aménagé)."""
        return [("staff", list(self.staff_links), False,
                 lambda link: _("Accompagnant {name}", name=link.non_teaching_staff.display_name if link.non_teaching_staff else "?"))]

    def _new_period(self, vals: dict):
        from backend.app.modules.base_school.models.dated_periods import coerce_date
        new_begin = coerce_date(vals["start_date"]) if "start_date" in vals else self.start_date
        new_end = coerce_date(vals["end_date"]) if "end_date" in vals else self.end_date
        return new_begin, new_end

    def save_confirmations(self, db: Session, vals: dict) -> Optional[dict]:
        """
        Mécanisme générique de confirmation à l'enregistrement (architecture.md) : effets d'un
        changement de dates du projet sur les lignes qui ont leurs propres dates, à confirmer
        avant d'enregistrer. None si rien n'est touché.
        """
        if "start_date" not in vals and "end_date" not in vals:
            return None
        from backend.app.modules.base_school.models.dated_periods import period_change_items
        new_begin, new_end = self._new_period(vals)
        items = period_change_items(self._period_dependents(), self.start_date, self.end_date, new_begin, new_end)
        if not items:
            return None
        return {
            "title": _("Changement de dates du projet"),
            "message": _("Ces lignes ont leurs propres dates. Choisissez ce qu'elles deviennent avec les nouvelles dates du projet."),
            "items": items,
        }

    def update(self, db: Session, vals: dict, **kwargs):
        """Applique les choix confirmés (`_save_confirmation_answers`, posé par l'appel générique)
        APRÈS la mise à jour du projet, puis vérifie qu'aucune ligne ne sort plus de ses dates."""
        from backend.app.modules.base_school.models.dated_periods import (
            apply_period_change,
            outside_lines,
            period_change_items,
        )
        if "start_date" not in vals and "end_date" not in vals:
            return super().update(db, vals, **kwargs)
        old_begin, old_end = self.start_date, self.end_date
        new_begin, new_end = self._new_period(vals)
        dependents = self._period_dependents()
        items = period_change_items(dependents, old_begin, old_end, new_begin, new_end)
        answers = getattr(self, "_save_confirmation_answers", None)
        if items and answers is None:
            raise ValueError(_("Des lignes de ce projet ont leurs propres dates hors de la nouvelle période : {value}.", value=", ".join(item["label"] for item in items)))
        result = super().update(db, vals, **kwargs)
        lines_by_key = {f"{prefix}:{line.id}": (line, can_detach) for prefix, lines, can_detach, _label in dependents for line in lines}
        for item in items:
            line, can_detach = lines_by_key[item["key"]]
            answer = (answers or {}).get(item["key"], item["default"])
            apply_period_change(db, line, answer, old_begin, old_end, new_begin, new_end, "accompaniment_project_id" if can_detach else None)
        db.refresh(self)
        remaining = outside_lines(self._period_dependents(), new_begin, new_end)
        if remaining:
            raise ValueError(_("Ces lignes sortent encore des dates du projet : {value}.", value=", ".join(remaining)))
        return result

    @property
    def display_name(self) -> str:
        """« PPS — Paul Martin (01/09/2026 – 30/06/2027) » : un projet se lit avec son élève, ses dates
        le distinguent d'un autre projet du même dispositif."""
        code = self.project_type.code if self.project_type else "?"
        student = self.student.display_name if self.student else "?"
        start = self.start_date.strftime("%d/%m/%Y") if self.start_date else "…"
        end = self.end_date.strftime("%d/%m/%Y") if self.end_date else "…"
        return f"{code} — {student} ({start} – {end})"

    @constrains()
    def _check_end_date_after_start_date(self, db: Session):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError(_("La date de fin doit être postérieure ou égale à la date de début."))


class StudentAccompanimentStaffLink(Base):
    """
    Accompagnant (personnel non enseignant, typiquement un AESH) d'un projet d'accompagnement, sur
    une période (spec.md, « Accompagnants (AESH) »). Dates vides : celles du projet ; comme
    StudentClassPartLink, un lien clos est de l'historique.
    """
    __tablename__ = "student_accompaniment_staff_links"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("non_teaching_staff", "project.project_type", "project.student")

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("student_accompaniment_projects.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Projet d'accompagnement")})
    non_teaching_staff_id: Mapped[int] = mapped_column(Integer, ForeignKey("non_teaching_staffs.id", ondelete="CASCADE"), nullable=False, index=True, info={"label": N_("Accompagnant")})
    begin_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de début"), "help": N_("Vide : celle du projet.")})
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de fin"), "help": N_("Vide : celle du projet.")})

    project: Mapped["StudentAccompanimentProject"] = relationship("StudentAccompanimentProject", back_populates="staff_links")
    non_teaching_staff: Mapped["NonTeachingStaff"] = relationship("NonTeachingStaff")

    @property
    def effective_begin_date(self) -> Optional[date]:
        return self.begin_date if self.begin_date is not None else (self.project.start_date if self.project else None)

    @property
    def effective_end_date(self) -> Optional[date]:
        return self.end_date if self.end_date is not None else (self.project.end_date if self.project else None)

    def is_active_on(self, on_date: date) -> bool:
        begin, end = self.effective_begin_date, self.effective_end_date
        return (begin is None or begin <= on_date) and (end is None or on_date <= end)

    @property
    def display_name(self) -> str:
        staff = self.non_teaching_staff.display_name if self.non_teaching_staff else "?"
        return f"{staff} — {self.project.display_name}" if self.project else staff

    @constrains()
    def _check_dates(self, db: Session):
        begin, end = self.effective_begin_date, self.effective_end_date
        if begin and end and end < begin:
            raise ValueError(_("La date de fin doit être postérieure ou égale à la date de début."))
        project = self.project
        if project is None:
            return
        if self.begin_date and project.start_date and self.begin_date < project.start_date:
            raise ValueError(_("L'accompagnement commence avant le projet ({value}).", value=project.start_date.strftime("%d/%m/%Y")))
        if self.end_date and project.end_date and self.end_date > project.end_date:
            raise ValueError(_("L'accompagnement finit après le projet ({value}).", value=project.end_date.strftime("%d/%m/%Y")))


class StudentParentLink(Base):
    """
    Rattachement d'un responsable (`Parent`) à un élève (SIECLE `RESPONSABLES/RESPONSABLE`),
    remplace les anciens `Student.parent1_id`/`parent2_id` — plafonnés à deux responsables sans
    distinction de rôle au-delà de l'ordre. Un élève peut désormais avoir un nombre quelconque de
    responsables (parents séparés, tuteur tiers, assistante familiale...), chacun avec son propre
    lien de parenté et ses propres droits.
    """
    __tablename__ = "student_parent_links"
    # Jamais dupliqué seul (architecture.md § 15.AM) : un responsable n'est rattaché qu'une fois à un élève (recopié avec son élève).
    __copyable__ = False
    _unique = [
        ("uq_student_parent_links_student_parent", ("student_id", "parent_id"),
         N_("Ce responsable est déjà rattaché à cet élève.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Élève"), "widget": "many2one_avatar"})
    parent_id: Mapped[int] = mapped_column(Integer, ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Responsable")})
    # SIECLE CODE_PARENTE : nomenclature non fermée, complétée dynamiquement à l'import.
    relative_link_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_relative_links.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Lien de parenté")})
    # SIECLE RESP_LEGAL : 0=Autre, 1=Responsable légal 1, 2=Responsable légal 2 (nomenclature seedée).
    legal_guardian_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("ref_legal_guardians.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Responsabilité légale")})
    # SIECLE NIVEAU_RESPONSABILITE : domaine non établi (voir FORMATS_JUSTIFICATION.md côté GEPI),
    # conservé en texte libre plutôt que forcé dans une énumération inventée.
    responsibility_level: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, info={"label": N_("Niveau de responsabilité")})
    pays_school_fees: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Paie les frais scolaires")})
    is_financially_responsible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Responsable financier")})
    receives_financial_aid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Perçoit les aides financières")})
    is_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false(), info={"label": N_("Contact")})

    student: Mapped["Student"] = relationship("Student", back_populates="parent_links")
    parent: Mapped["Parent"] = relationship("Parent", back_populates="student_links")
    relative_link: Mapped[Optional["RefRelativeLink"]] = relationship("RefRelativeLink")
    legal_guardian: Mapped[Optional["RefLegalGuardian"]] = relationship("RefLegalGuardian")



class StudentClassPartLink(Base):
    """
    Rattachement d'un élève à une partie de classe (`ClassPart`), avec sa période d'appartenance —
    remplace l'ancienne table de jointure `student_class_parts` (Many-to-Many sans date), qui ne
    pouvait représenter qu'un état courant, jamais un historique.

    Un élève peut quitter une partie de classe puis y revenir plus tard (ex. suspension d'option
    un trimestre, retour ensuite) : plusieurs lignes pour le MÊME couple (student_id, class_part_id)
    sont donc légitimes, tant que leurs `begin_date` diffèrent — d'où l'unicité sur le triplet
    (class_part_id, student_id, begin_date) plutôt que sur le seul couple. `end_date` est NULL tant
    que le rattachement est en cours ; c'est ce NULL qui définit l'appartenance ACTUELLE (voir
    Student.class_parts, viewonly filtré sur ce critère), pas la présence de la ligne elle-même.
    """
    __tablename__ = "student_class_part_links"
    # Jamais dupliqué seul (architecture.md § 15.AM) : un rattachement par élève, partie de classe et date (recopié avec son élève).
    __copyable__ = False
    _unique = [
        ("uq_student_class_part_links_part_student_begin", ("class_part_id", "student_id", "begin_date"),
         N_("Cet élève a déjà un rattachement à cette partie de classe commençant à la même date.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_part_id: Mapped[int] = mapped_column(Integer, ForeignKey("class_parts.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Partie de classe")})
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Élève"), "widget": "many2one_avatar"})
    begin_date: Mapped[date] = mapped_column(Date, nullable=False, info={"label": N_("Date de début")})
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, info={"label": N_("Date de fin")})

    class_part: Mapped["ClassPart"] = relationship("ClassPart", back_populates="student_links")
    student: Mapped["Student"] = relationship("Student", back_populates="class_part_links")

    @constrains()
    def _check_exit_date_after_begin_date(self, db: Session):
        if self.end_date and self.end_date < self.begin_date:
            raise ValueError(_("La date de fin doit être postérieure ou égale à la date de début."))

    @constrains("class_part_id", "student_id", "end_date")
    def _check_no_two_open_links(self, db: Session):
        """Au plus UN rattachement ouvert (end_date NULL) à la fois pour un même couple élève /
        partie de classe — sans quoi « appartenance actuelle » (end_date IS NULL) cesserait de
        désigner une période unique, et Student.class_parts pourrait lister deux fois la même
        partie de classe."""
        if self.end_date is not None:
            return
        duplicate = db.query(StudentClassPartLink).filter(
            StudentClassPartLink.class_part_id == self.class_part_id,
            StudentClassPartLink.student_id == self.student_id,
            StudentClassPartLink.end_date.is_(None),
            StudentClassPartLink.id != (self.id or 0),
        ).first()
        if duplicate:
            raise ValueError(
                _("Cet élève a déjà un rattachement ouvert (sans date de fin) à cette partie de "
                "classe — clôturez-le (renseignez sa date de fin) avant d'en ouvrir un nouveau.")
            )

    @constrains("class_part_id", "student_id", "end_date")
    def _check_coherence_when_active(self, db: Session):
        """
        Cohérence entre l'élève et sa partie de classe — vérifiée UNIQUEMENT quand CE lien est
        actif (end_date NULL) : c'est le seul état qui doit rester cohérent, un lien clos est de
        l'historique et peut légitimement référencer une division que l'élève a quittée depuis (ce
        modèle ne date pas les changements de Student.division_id lui-même). Portée ici, sur
        StudentClassPartLink, et non sur Student : c'est la création/modification d'un LIEN qui
        doit être bloquée, pas celle de l'élève — lui n'est pour rien dans cette écriture-ci.
        """
        if self.end_date is not None:
            return
        from backend.app.modules.base_school.models.group import ClassPart
        student = self.student or db.get(Student, self.student_id)
        class_part = self.class_part or db.get(ClassPart, self.class_part_id)
        if not (student and class_part):
            return

        if class_part.division_id != student.division_id:
            raise ValueError(
                _("L'élève {first_name} {last_name} ne peut pas appartenir à la partie de classe {name} car elle depend d'une autre division.", first_name=student.first_name, last_name=student.last_name, name=class_part.name)
            )

        autres_actifs = db.query(StudentClassPartLink).filter(
            StudentClassPartLink.student_id == self.student_id,
            StudentClassPartLink.end_date.is_(None),
            StudentClassPartLink.id != (self.id or 0),
        ).all()
        for autre in autres_actifs:
            autre_part = autre.class_part or db.get(ClassPart, autre.class_part_id)
            if autre_part and autre_part.partition_id == class_part.partition_id:
                raise ValueError(
                    _("L'élève {first_name} {last_name} ne peut pas appartenir à deux parties de la même partition.", first_name=student.first_name, last_name=student.last_name)
                )

    @classmethod
    def create(cls, db: Session, vals: dict):
        record = super().create(db, vals)
        record._ensure_class_part_links(db)
        return record

    def update(self, db: Session, vals: dict):
        result = super().update(db, vals)
        self._ensure_class_part_links(db)
        return result

    def _ensure_class_part_links(self, db: Session) -> None:
        """
        **Le lien suit les élèves** (proposition_pre_rentree.md, P10, lot 5) : un élève inscrit dans
        cette partie et dans une autre partie de sa classe (forcément d'une autre partition, voir
        _check_coherence_when_active) a ses deux parties liées — le lien est recréé, « créé
        automatiquement », s'il avait été ôté. Sans cela, ôter des liens deviendrait dangereux.
        Écrit après l'enregistrement, pas dans le @constrains, qui ne fait que vérifier.
        """
        if self.end_date is not None:
            return
        from sqlalchemy import and_, or_

        from backend.app.modules.base_school.models.group import ClassPart, ClassPartLink
        part = db.get(ClassPart, self.class_part_id)
        if part is None:
            return
        others = [
            other for other in db.query(ClassPart).join(StudentClassPartLink, StudentClassPartLink.class_part_id == ClassPart.id)
            .filter(StudentClassPartLink.student_id == self.student_id, StudentClassPartLink.end_date.is_(None),
                    ClassPart.id != part.id).all()
            if other.division_id == part.division_id and other.partition_id != part.partition_id
        ]
        if not others:
            return
        pairs = {(min(part.id, other.id), max(part.id, other.id)) for other in others}
        existing = {
            (link.class_part_a_id, link.class_part_b_id) for link in db.query(ClassPartLink).filter(or_(*[
                and_(ClassPartLink.class_part_a_id == a, ClassPartLink.class_part_b_id == b) for a, b in pairs
            ])).all()
        }
        for a, b in sorted(pairs - existing):
            ClassPartLink.create(db, {"class_part_a_id": a, "class_part_b_id": b, "_system_write": True})
