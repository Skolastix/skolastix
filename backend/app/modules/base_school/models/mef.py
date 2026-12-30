from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, false as sa_false
from sqlalchemy.orm import relationship, Session
from backend.app.core.models.base import Base, batch_value, constrains, exposed, related_field
from backend.app.core.i18n import _, N_

class Mef(Base):
    __tablename__ = "mefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Libellé"), "placeholder": N_("ex: 6EME")})
    # Frontière de mutualisation de l'effectif réduit entre Service de MEF différents (voir
    # Service._reduced_pool_services) — obligatoire : un MEF représente toujours un niveau de
    # formation précis, jamais ambigu.
    ref_grade_id: Mapped[int] = mapped_column(Integer, ForeignKey("ref_grades.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Niveau")})
    forecast_student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Effectif prévisionnel d'élèves"), "min": 0, "max": 1000})
    max_students_per_class: Mapped[int] = mapped_column(Integer, nullable=False, default=30, info={"label": N_("Capacité maximale par classe"), "min": 1, "max": 100})

    # Relations de navigation
    school: Mapped[Optional["School"]] = relationship("School")
    ref_grade: Mapped[Optional["RefGrade"]] = relationship("RefGrade")
    mef_services: Mapped[list["MefService"]] = relationship(
        "MefService", back_populates="mef", passive_deletes="all",
        info={"copy": True,
            "label": N_("Services MEF"),
            "widgetParams": {
                "columns": [
                    {"key": "subject_id", "label": N_("Matière")},
                    {"key": "discipline_id", "label": N_("Discipline"), "resource": "disciplines"},
                    {"key": "student_count", "label": N_("Effectif")},
                ]
            }
        }
    )
    division_links: Mapped[list["MefDivision"]] = relationship("MefDivision", back_populates="mef", passive_deletes="all", info={"label": N_("Classes liées")})

class MefService(Base):
    """
    Gabarit réglementaire : dotation d'heures par matière pour un MEF. Sert de patron pour
    générer un Service (opérationnel) par Division associée au MEF. weekly_hours a été
    remplacé par une décomposition par type de comptage (classe entière / effectif réduit /
    effectif dédoublé), car un même volume horaire peut se répartir différemment selon ces trois
    modalités (ex: 2h30 = 2h en classe entière + 30min en effectif dédoublé).
    """
    __tablename__ = "mef_services"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("subject", "mef")
    # Jamais dupliqué seul (architecture.md § 15.AM) : un seul service par couple MEF/matière (recopié avec son MEF).
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mef_id: Mapped[int] = mapped_column(Integer, ForeignKey("mefs.id", ondelete="CASCADE"), nullable=False, info={"label": N_("MEF")})
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Matière")})
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Discipline")})

    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Effectif attendu par division"), "min": 0, "max": 50})

    # is_excluded_from_sts : ajouté par le module timetable_french (exclusion de la remontée STS).

    # Relations de navigation
    mef: Mapped[Optional["Mef"]] = relationship("Mef", back_populates="mef_services")
    # Niveau du MEF d'origine (voir Mef.ref_grade_id) — lecture seule, jamais divergent.
    ref_grade_id = related_field("mef", "ref_grade_id", info={"label": N_("Niveau"), "resource": "ref_grades", "readOnly": True})
    subject: Mapped[Optional["Subject"]] = relationship("Subject", back_populates="mef_services")
    discipline: Mapped[Optional["Discipline"]] = relationship("Discipline")
    services: Mapped[list["Service"]] = relationship("Service", back_populates="mef_service", info={"label": N_("Services générés")})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : la matière et le MEF, « Mathématiques — 6EME
        GENERALE »."""
        parts = [self.subject.name if self.subject else "", self.mef.name if self.mef else ""]
        return " — ".join(part for part in parts if part) or str(self.id or "")

    @constrains()
    def _check_unique_mef_subject_pair(self, db: Session):
        """
        Un seul MefService (gabarit) par couple (mef_id, subject_id) — le besoin en heures d'une
        matière pour un MEF donné est indépendant des professeurs qui la dispensent ensuite : la
        multiplicité vient de Service (un par groupe/division, voir Service._MEF_SERVICE_MIRROR_FIELDS),
        jamais de MefService lui-même. Condition nécessaire à la recherche "find-or-create" du
        wizard de génération des groupes de spécialité (wizard_specialty_group_generation.py).
        """
        duplicate = db.query(MefService).filter(
            MefService.mef_id == self.mef_id,
            MefService.subject_id == self.subject_id,
            MefService.id != self.id,
        ).first()
        if duplicate:
            raise ValueError(_("Un MefService existe déjà pour ce couple MEF/matière."))

    @classmethod
    def create(cls, db, vals: dict):
        """
        À la création d'un MefService, génère automatiquement un Service pour chaque
        Division déjà liée au MEF (via MefDivision) — propagation à sens unique, en
        création seulement (voir Service.generate_from_mef_service).
        """
        if not vals.get("discipline_id") and vals.get("subject_id"):
            # discipline_id est obligatoire (non-nullable) mais déjà porté par la matière —
            # défaut pratique si omis du payload, sans empêcher une discipline explicitement
            # différente d'être fournie (ex: matière interdisciplinaire).
            from backend.app.modules.base_school.models.subject import Subject
            subject = db.get(Subject, vals["subject_id"])
            if subject:
                vals["discipline_id"] = subject.discipline_id
        instance = super().create(db, vals)
        from backend.app.modules.base_school.models.service import Service
        mef_divisions = db.query(MefDivision).filter(MefDivision.mef_id == instance.mef_id).all()
        for mef_division in mef_divisions:
            Service.generate_from_mef_service(db, instance, mef_division)
        return instance

    def update(self, db, vals: dict):
        """
        À la modification d'un MefService, répercute les champs miroirs (voir
        Service._MEF_SERVICE_MIRROR_FIELDS) sur tous les Service déjà générés à partir de ce
        gabarit — y compris ceux ayant déjà divergé manuellement (is_synced_with_mef_service
        à False), qui perdent donc leurs ajustements locaux à chaque mise à jour du gabarit.
        Propagation forcée à chaque modification, contrairement à la création qui ne génère
        qu'une fois (voir Service.generate_from_mef_service). Reste à sens unique dans l'autre
        sens : modifier un Service n'impacte jamais son MefService d'origine.
        """
        instance = super().update(db, vals)
        from backend.app.modules.base_school.models.service import Service
        mirror_vals = self._mirror_vals_for_services()
        services = db.query(Service).filter(Service.mef_service_id == self.id).all()
        for service in services:
            service.update(db, dict(mirror_vals))
        return instance

    def _mirror_vals_for_services(self, **kwargs) -> dict:
        """
        Valeurs répercutées sur les Service générés à chaque modification du gabarit (voir update) —
        point d'extension : un module peut y ajouter une clé qui n'est pas un champ miroir mais
        doit redéclencher une règle du Service (timetable_preparation : effectif réduit).
        """
        from backend.app.modules.base_school.models.service import Service
        return {field: getattr(self, field) for field in Service._MEF_SERVICE_MIRROR_FIELDS}

    # Pas de delete() surchargé ici : Service.mef_service_id porte ondelete="CASCADE" (décision
    # métier : un Service généré ne doit jamais survivre à la suppression de son gabarit), donc
    # CRUDMixin._cascade_delete_dependents() supprime déjà les Service liés automatiquement
    # (et transitivement leurs ServiceRepartition) — voir base.py.

class MefDivision(Base):
    """
    Objet de liaison entre un MEF et une Division. Porte les effectifs propres à ce
    couple : l'effectif prévu est saisi manuellement, l'effectif calculé reflète le
    nombre d'élèves réellement répartis dans la division (indépendant du MEF lié).
    """
    __tablename__ = "mef_divisions"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("mef", "division")

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mef_id: Mapped[int] = mapped_column(Integer, ForeignKey("mefs.id", ondelete="CASCADE"), nullable=False, info={"label": N_("MEF")})
    division_id: Mapped[int] = mapped_column(Integer, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Division")})
    forecast_student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Effectif prévu"), "min": 0, "max": 50})

    # Relations de navigation
    mef: Mapped[Optional["Mef"]] = relationship("Mef", back_populates="division_links")
    division: Mapped[Optional["Division"]] = relationship("Division", back_populates="mef_links")

    @classmethod
    def create(cls, db, vals: dict):
        """
        À la création d'un MefDivision (rattachement d'une classe à un MEF), génère
        automatiquement un Service pour chaque MefService déjà existant du MEF — propagation
        à sens unique, en création seulement (voir Service.generate_from_mef_service).
        """
        instance = super().create(db, vals)
        from backend.app.modules.base_school.models.service import Service
        mef_services = db.query(MefService).filter(MefService.mef_id == instance.mef_id).all()
        for mef_service in mef_services:
            Service.generate_from_mef_service(db, mef_service, instance)
        return instance

    @constrains()
    def _check_unique_mef_division(self, db: Session):
        """Un MEF au plus une fois par classe — vérifié en Python pour un message clair (même patron
        que StudentParentLink._check_unique_student_parent). L'ancien widget de la fiche classe
        écartait les MEF déjà liés de sa liste de choix ; la liste intégrée (widget one2many) ne le
        fait pas, le serveur est seul juge."""
        duplicate = db.query(MefDivision).filter(
            MefDivision.mef_id == self.mef_id,
            MefDivision.division_id == self.division_id,
            MefDivision.id != (self.id or 0),
        ).first()
        if duplicate:
            raise ValueError(_("Ce MEF est déjà rattaché à cette classe."))

    @property
    def display_name(self) -> str:
        mef_name = self.mef.name if self.mef else str(self.mef_id)
        division_name = self.division.name if self.division else str(self.division_id)
        return f"{mef_name} - {division_name}"

    @exposed(batch="_compute_student_counts")
    @property
    def computed_student_count(self) -> int:
        """Élèves de la classe inscrits dans ce MEF — calculé par lot (audit BACK-2)."""
        return batch_value(self, "computed_student_count", 0)

    @classmethod
    def _compute_student_counts(cls, db: Session, records: list, fields: set) -> dict:
        counts = cls.student_counts(db, [link.division_id for link in records if link.division_id])
        return {"computed_student_count": {
            link.id: counts.get((link.division_id, link.mef_id), 0) if link.division_id else 0 for link in records
        }}

    @staticmethod
    def student_counts(db: Session, division_ids) -> dict:
        """
        Élèves par (classe, MEF) pour ces classes, en UNE requête groupée — la source des effectifs
        calculés des liens MEF–classe et des classes (`Division.total_computed_student_count`).
        Requête de l'ORM ordinaire : les règles de lecture de l'utilisateur s'y appliquent, comme au
        comptage ligne par ligne qu'elle remplace.
        """
        from sqlalchemy import func, select
        from backend.app.modules.base_school.models.student import Student

        ids = sorted(set(division_ids))
        if not ids:
            return {}
        rows = db.execute(
            select(Student.division_id, Student.mef_id, func.count(Student.id))
            .where(Student.division_id.in_(ids))
            .group_by(Student.division_id, Student.mef_id)
        ).all()
        return {(division_id, mef_id): count for division_id, mef_id, count in rows}
