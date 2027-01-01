from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, batch_value, exposed, related_field

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.service import Service
    from backend.app.modules.base_school.models.subject import Subject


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
                    {"key": "generates_class_services", "label": N_("Service par classe")},
                    # Services de la ligne qui s'écartent du gabarit (retouches gardées par la
                    # recopie champ par champ, spec.md § 4bis).
                    {"key": "diverging_service_count", "label": N_("Services retouchés")},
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
    # Un seul MefService (gabarit) par couple MEF/matière : le besoin en heures d'une matière pour un
    # MEF ne dépend pas des professeurs qui la dispensent ; la multiplicité vient de Service (un par
    # groupe ou classe, voir Service._MEF_SERVICE_MIRROR_FIELDS). Condition de la recherche
    # « trouver ou créer » de l'assistant des groupes de spécialité. Règle tenue par la base
    # (core/models/unique.py).
    _unique = [
        ("uq_mef_services_mef_subject", ("mef_id", "subject_id"),
         N_("Un MefService existe déjà pour ce couple MEF/matière.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mef_id: Mapped[int] = mapped_column(Integer, ForeignKey("mefs.id", ondelete="CASCADE"), nullable=False, info={"label": N_("MEF")})
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Matière")})
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Discipline")})

    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Effectif attendu par division"), "min": 0, "max": 50})
    # Ligne d'une spécialité enseignée en groupes (spec.md § 4bis, « Ligne sans service par
    # classe ») : à False, aucun Service de classe n'est généré pour cette ligne — ni pour les
    # classes déjà rattachées, ni pour une classe rattachée plus tard.
    generates_class_services: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={"label": N_("Service par classe")})

    # is_excluded_from_sts : ajouté par le module timetable_french (exclusion de la remontée STS).

    # Relations de navigation
    mef: Mapped[Optional["Mef"]] = relationship("Mef", back_populates="mef_services")
    # Niveau du MEF d'origine (voir Mef.ref_grade_id) — lecture seule, jamais divergent.
    ref_grade_id = related_field("mef", "ref_grade_id", info={"label": N_("Niveau"), "resource": "ref_grades", "readOnly": True})
    # Établissement du MEF, relais du Service.school_id (champ de support, ni colonne ni fiche).
    school_id = related_field("mef", "school_id", info={"label": N_("Établissement"), "resource": "schools", "readOnly": True, "hidden": True})
    subject: Mapped[Optional["Subject"]] = relationship("Subject", back_populates="mef_services")
    discipline: Mapped[Optional["Discipline"]] = relationship("Discipline")
    services: Mapped[list["Service"]] = relationship("Service", back_populates="mef_service", info={"label": N_("Services générés")})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : la matière et le MEF, « Mathématiques — 6EME
        GENERALE »."""
        parts = [self.subject.name if self.subject else "", self.mef.name if self.mef else ""]
        return " — ".join(part for part in parts if part) or str(self.id or "")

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
        if not instance.generates_class_services:
            return instance
        from backend.app.modules.base_school.models.service import Service
        mef_divisions = db.query(MefDivision).filter(MefDivision.mef_id == instance.mef_id).all()
        for mef_division in mef_divisions:
            Service.generate_from_mef_service(db, instance, mef_division)
        return instance

    def update(self, db, vals: dict):
        """
        À la modification d'un MefService, recopie **champ par champ** (spec.md § 4bis,
        « Propagation champ par champ ») : seuls les champs miroirs (Service.
        _MEF_SERVICE_MIRROR_FIELDS) dont la valeur a changé, et chacun seulement sur les Service où
        il vaut encore l'ancienne valeur du gabarit — une retouche locale est gardée. Une
        modification sans rapport avec les champs miroirs ne touche aucun Service (leur découpage,
        régénéré à chaque recopie d'une durée, n'est donc plus perdu pour rien). Toujours à sens
        unique : modifier un Service n'impacte jamais son MefService.
        """
        before = self._service_snapshot()
        generated_class_services = self.generates_class_services
        instance = super().update(db, vals)
        changed = {name for name, value in before.items() if getattr(self, name) != value}
        if changed:
            self._propagate_to_services(db, before, changed)
        if generated_class_services and not self.generates_class_services:
            from backend.app.modules.base_school.models.service import Service
            class_services = db.query(Service).filter(Service.mef_service_id == self.id, Service.mef_division_id.isnot(None)).all()
            self._retire_class_services(db, class_services)
        return instance

    def _service_snapshot(self, **kwargs) -> dict:
        """
        Valeurs du gabarit dont un changement concerne ses Service, lues avant la modification —
        point d'extension : un module y ajoute une valeur qui n'est pas un champ miroir mais dont
        le changement doit redéclencher une règle du Service (timetable_preparation : effectif
        réduit).
        """
        from backend.app.modules.base_school.models.service import Service
        return {field: getattr(self, field) for field in Service._MEF_SERVICE_MIRROR_FIELDS}

    def _propagate_to_services(self, db, before: dict, changed: set) -> None:
        from backend.app.modules.base_school.models.service import Service
        mirror = set(Service._MEF_SERVICE_MIRROR_FIELDS) & changed
        services = db.query(Service).filter(Service.mef_service_id == self.id).order_by(Service.id).all()
        plan = {
            service.id: {field: getattr(self, field) for field in mirror if getattr(service, field) == before[field]}
            for service in services
        }
        self._adjust_propagation(db, services, before, changed, plan)
        for service in services:
            if plan[service.id]:
                service.update(db, plan[service.id])

    def _adjust_propagation(self, db, services: list, before: dict, changed: set, plan: dict, **kwargs) -> None:
        """
        Point d'extension : corrige le plan de recopie (`plan` : id du Service → valeurs à écrire)
        avant qu'il ne soit appliqué — timetable_preparation y applique la règle des alignements et
        recalcule l'effectif réduit.
        """

    def _retire_class_services(self, db, class_services: list, **kwargs) -> None:
        """
        Point d'extension, appelé quand la ligne passe à « pas de service par classe » : que faire
        des services de classe déjà créés. Rien ici (le socle n'a pas d'heures) ;
        timetable_preparation les met à 0 h (spec.md § 4bis).
        """

    @exposed(info={"label": N_("Services retouchés"), "readOnly": True})
    @property
    def diverging_service_count(self) -> int:
        """Nombre de Service générés à partir de ce gabarit qui s'en écartent sur un champ miroir."""
        return sum(1 for service in self.services if not service.is_synced_with_mef_service)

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
    # Jamais dupliqué seul (architecture.md § 15.AM) : la copie aurait le même couple MEF/classe.
    __copyable__ = False
    # Un MEF au plus une fois par classe. La liste intégrée de la fiche classe ne retire pas les MEF
    # déjà liés de ses choix : la base est seule juge (core/models/unique.py).
    _unique = [
        ("uq_mef_divisions_mef_division", ("mef_id", "division_id"), N_("Ce MEF est déjà rattaché à cette classe.")),
    ]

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
        mef_services = db.query(MefService).filter(MefService.mef_id == instance.mef_id, MefService.generates_class_services.is_(True)).all()
        for mef_service in mef_services:
            Service.generate_from_mef_service(db, mef_service, instance)
        return instance

    @property
    def display_name(self) -> str:
        mef_name = self.mef.name if self.mef else str(self.mef_id)
        division_name = self.division.name if self.division else str(self.division_id)
        return f"{mef_name} - {division_name}"

    # Champ calculé STOCKÉ (core/models/stored.py, architecture.md § 5.I), recalculé quand un élève
    # entre dans la classe, en sort ou change de MEF.
    @exposed(store=True, batch="_compute_student_counts", depends=("mef_id", "division_id", "division.students.mef_id"))
    @property
    def computed_student_count(self) -> int:
        """Élèves de la classe inscrits dans ce MEF — calculé par lot (une requête groupée)."""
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
        stockés des liens MEF–classe et des classes (`Division.total_computed_student_count`),
        exécutée par le recalcul des champs stockés, sans règle de lecture (core/models/stored.py).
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
