from typing import TYPE_CHECKING, Optional

from sqlalchemy import Column, ForeignKey, Integer, Table
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed, related_field, requires_access

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.group import Group
    from backend.app.modules.base_school.models.mef import MefDivision, MefService
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher

service_teachers = Table(
    "service_teachers",
    Base.metadata,
    Column("service_id", Integer, ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
    Column("teacher_id", Integer, ForeignKey("teachers.id", ondelete="CASCADE"), primary_key=True),
)









class Service(Base):
    """
    Service opérationnel : affectation réelle qui lie une structure (Division via MefDivision,
    ou Groupe), un ou plusieurs professeurs et une matière. Toujours généré à partir d'un
    MefService (gabarit réglementaire) — jamais créé ni supprimé directement, uniquement via la
    propagation MefService/MefDivision (voir MefService.create()/.update()/.delete() et
    MefDivision.create()) — mais librement modifiable ensuite sans impact sur son gabarit d'origine
    (propagation à sens unique). is_synced_with_mef_service permet de détecter la dérive.
    """
    __tablename__ = "services"
    # Relations lues par display_name, préchargées en lot pour nommer une page (base.py).
    _display_name_depends = ("subject", "group", "mef_division.division", "mef_service.mef")
    # Jamais dupliqué seul (architecture.md § 15.AM) : générés automatiquement par couple service MEF/classe.
    __copyable__ = False
    # Un seul Service par couple MefService/MefDivision (un service de groupe, sans MefDivision,
    # n'est pas concerné : deux NULL sont distincts). Règle tenue par la base (core/models/unique.py).
    _unique = [
        ("uq_services_mef_service_mef_division", ("mef_service_id", "mef_division_id"),
         N_("Un Service existe déjà pour ce couple MefService/MefDivision (générés automatiquement à la création du MefService ou du MefDivision).")),
    ]
    # Recherche par nom dans un filtre (access_control._name_search_clause, architecture.md § 15.AO),
    # sur les parties du nom calculé : la matière, le groupe, la classe, le MEF.
    _rec_names_search = ["subject.name", "group.name", "mef_division.division.name", "mef_service.mef.name"]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # nullable=False + ondelete=CASCADE : un Service n'existe jamais sans son MefService d'origine
    # (ni à la création, ni après coup) — il ne doit jamais survivre à la suppression de son gabarit.
    mef_service_id: Mapped[int] = mapped_column(Integer, ForeignKey("mef_services.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Service MEF d'origine"), "readOnly": True})
    mef_division_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("mef_divisions.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Lien MEF/Division")})
    group_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("groups.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Groupe")})
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Matière")})
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="RESTRICT"), nullable=False, info={"label": N_("Discipline")})

    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Effectif"), "min": 0, "max": 50})

    # is_excluded_from_sts : ajouté par le module timetable_french, qui le complète aussi dans
    # _MEF_SERVICE_MIRROR_FIELDS ci-dessous.

    # Champs mirroir du MefService d'origine : copiés à la génération, comparés par
    # is_synced_with_mef_service. student_count est volontairement exclu (voir MefService.student_count).
    # Un module qui ajoute un champ miroir le déclare dans son extension de Service, en reprenant
    # la liste courante : `_MEF_SERVICE_MIRROR_FIELDS = Service._MEF_SERVICE_MIRROR_FIELDS + (…,)`.
    # reduced_group_student_count n'en fait plus partie : c'est désormais un related_field (voir
    # plus bas), toujours lu en direct depuis mef_service, donc il ne peut plus diverger.
    _MEF_SERVICE_MIRROR_FIELDS: tuple[str, ...] = ("subject_id", "discipline_id")

    # Action groupée « Réinitialiser depuis le MEF » (spec.md § 4bis) : une retouche locale est gardée par la
    # recopie champ par champ du gabarit ; cette action est le moyen de la défaire volontairement.
    # Un module qui déclare ses propres actions sur Service les ajoute à cette liste.
    __actions__ = [
        {
            "id": "revert_to_mef_bulk",
            "label": N_("Réinitialiser depuis le MEF"),
            "type": "bulk_api",
            "icon": "fa-undo",
        },
    ]

    # Relations de navigation
    mef_service: Mapped[Optional["MefService"]] = relationship("MefService", back_populates="services")
    mef_division: Mapped[Optional["MefDivision"]] = relationship("MefDivision")
    division_id = related_field("mef_division", "division_id", info={"label": N_("Division"), "resource": "divisions", "readOnly": True})
    mef_id = related_field("mef_division", "mef_id", info={"label": N_("MEF"), "resource": "mefs", "readOnly": True})
    # Niveau du MEF d'origine (chaîné via mef_service.ref_grade_id, lui-même related vers Mef) —
    # frontière de mutualisation de l'effectif réduit (voir _reduced_pool_services).
    ref_grade_id = related_field("mef_service", "ref_grade_id", info={"label": N_("Niveau"), "resource": "ref_grades", "readOnly": True})
    # Établissement du MEF d'origine (chaîné via mef_service.school_id, lui-même related vers Mef) :
    # de quoi filtrer ou regrouper les services par établissement (tableau croisé, filtres).
    school_id = related_field("mef_service", "school_id", info={"label": N_("Établissement"), "resource": "schools", "readOnly": True})
    group: Mapped[Optional["Group"]] = relationship("Group")
    subject: Mapped[Optional["Subject"]] = relationship("Subject")
    discipline: Mapped[Optional["Discipline"]] = relationship("Discipline")
    teachers: Mapped[list["Teacher"]] = relationship("Teacher", secondary=service_teachers, info={"label": N_("Enseignants"), "widget": "many2many_tags_avatar"})

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : la matière et le public — le groupe, sinon la
        classe, sinon le MEF —, « Mathématiques — 6A »."""
        subject = self.subject.name if self.subject else ""
        if self.group is not None:
            audience = self.group.name
        elif self.mef_division is not None and self.mef_division.division is not None:
            audience = self.mef_division.division.name
        elif self.mef_service is not None and self.mef_service.mef is not None:
            audience = self.mef_service.mef.name
        else:
            audience = ""
        return " — ".join(part for part in (subject, audience) if part) or str(self.id or "")

    @constrains()
    def _check_structure_exclusivity(self, db: Session):
        if self.mef_division_id and self.group_id:
            raise ValueError(_("Un service ne peut pas être rattaché à la fois à une Division (via MEF/Division) et à un Groupe."))
        if not self.mef_division_id and not self.group_id:
            raise ValueError(_("Un service doit être rattaché soit à une Division (via MEF/Division), soit à un Groupe."))

    @constrains()
    def _check_mef_consistency(self, db: Session):
        if self.mef_division_id and self.mef_service and self.mef_division:
            if self.mef_service.mef_id != self.mef_division.mef_id:
                raise ValueError(_("Le service MEF d'origine et le lien MEF/Division doivent concerner le même MEF."))

    @exposed
    @property
    def is_synced_with_mef_service(self) -> bool:
        ms = self.mef_service
        return all(getattr(self, f) == getattr(ms, f) for f in self._MEF_SERVICE_MIRROR_FIELDS)

    @classmethod
    @requires_access("write")
    def revert_to_mef_bulk(cls, db: Session, ids: list[int]) -> dict:
        """
        Action groupée « Réinitialiser depuis le MEF » (voir __actions__) : redonne aux Service listés toutes les
        valeurs miroirs de leur gabarit (_MEF_SERVICE_MIRROR_FIELDS, extensions comprises). Un
        service déjà conforme est laissé tel quel.
        """
        services = db.query(cls).filter(cls.id.in_(ids)).order_by(cls.id).all()
        reverted = 0
        for service in services:
            template = service.mef_service
            vals = {
                field: getattr(template, field)
                for field in cls._MEF_SERVICE_MIRROR_FIELDS
                if getattr(service, field) != getattr(template, field)
            }
            if vals:
                service.update(db, vals)
                reverted += 1
        return {"reverted_count": reverted}

    @classmethod
    def generate_from_mef_service(cls, db: Session, mef_service: "MefService", mef_division: "MefDivision") -> "Service":
        """
        Crée un Service pour ce couple (MefService, MefDivision), en copiant les valeurs du
        gabarit. Appelé automatiquement par MefService.create() (pour chaque MefDivision déjà
        liée au MEF) et par MefDivision.create() (pour chaque MefService déjà existant du MEF) —
        propagation à sens unique, en création seulement (voir is_synced_with_mef_service pour
        détecter la dérive après coup, plutôt que de re-synchroniser de force sur update).
        """
        vals = {
            "mef_service_id": mef_service.id,
            "mef_division_id": mef_division.id,
            "student_count": mef_service.student_count,
        }
        for field in cls._MEF_SERVICE_MIRROR_FIELDS:
            vals[field] = getattr(mef_service, field)
        return cls.create(db, vals)

