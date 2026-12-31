from typing import TYPE_CHECKING, Optional

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, batch_value, exposed, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.group import ClassPartLink, Partition
    from backend.app.modules.base_school.models.mef import Mef, MefDivision
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.service import Service
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.base_school.models.teacher import Teacher

class Division(Base):
    __tablename__ = "divisions"

    # Action « Imprimer l'emploi du temps » : ajoutée par le module timetable_base.

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la classe"), "placeholder": N_("ex: 6EME_A")})
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom de la classe"), "placeholder": N_("ex: 6ème A")})
    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Nombre d'élèves"), "min": 0, "max": 50})
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#CCCCCC", info={"label": N_("Couleur"), "type": "color", "placeholder": N_("ex: #3498DB")})
    # is_excluded_from_sts : ajouté par le module timetable_french (exclusion de la remontée STS).

    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    main_teacher_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True, info={"label": N_("Professeur principal"), "widget": "many2one_avatar"})
    # preferred_classroom_id : ajouté par le module timetable_base.

    # Relations de navigation
    school: Mapped[Optional["School"]] = relationship("School")
    main_teacher: Mapped[Optional["Teacher"]] = relationship("Teacher", foreign_keys=[main_teacher_id])
    mef_links: Mapped[list["MefDivision"]] = relationship(
        "MefDivision", back_populates="division", passive_deletes="all",
        info={"copy": True,
            "label": N_("Effectifs par MEF"),
            "widgetParams": {
                "columns": [
                    {"key": "mef_id", "label": N_("MEF")},
                    {"key": "forecast_student_count", "label": N_("Effectif prévu")},
                    {"key": "computed_student_count", "label": N_("Effectif calculé"), "readOnly": True}
                ]
            }
        }
    )
    partitions: Mapped[list["Partition"]] = relationship("Partition", back_populates="division", passive_deletes="all", info={"copy": True, "label": N_("Partitions")})
    # Ressources › Classes › Actions : ôter, dans les classes sélectionnées, les liens entre parties
    # qu'aucun élève commun ne justifie (wizards/optional_link_removal.py). Un module qui ajoute des
    # actions aux classes reprend celles-ci (`Division.__actions__ + […]`).
    __actions__ = [{
        "id": "remove_optional_links",
        "label": N_("Supprimer les liens facultatifs"),
        "type": "bulk_wizard",
        "resourceKey": "wizard_optional_link_removals",
        "actionId": "remove_optional_links",
    }]

    # Liens entre parties de la classe (onglet « Liens entre parties » de la fiche) : chacun porte
    # sa classe (ClassPartLink.division_id, posée à la création).
    class_part_links: Mapped[list["ClassPartLink"]] = relationship("ClassPartLink", back_populates="division", passive_deletes="all", info={"copy": False, "label": N_("Liens entre parties")})
    students: Mapped[list["Student"]] = relationship("Student", back_populates="division", info={"label": N_("Élèves")})

    # Raccourci en lecture seule vers les MEF liés (la gestion réelle du lien passe par mef_links/MefDivision)
    mefs: Mapped[list["Mef"]] = relationship("Mef", secondary="mef_divisions", viewonly=True, info={"label": N_("MEF liés")})

    # Raccourci en lecture seule vers tous les Service de tous les MEF liés à cette classe
    # (traverse Division -> MefDivision -> Service en un seul saut, sans dépendre d'un seul MEF)
    services: Mapped[list["Service"]] = relationship(
        "Service",
        secondary="mef_divisions",
        primaryjoin="Division.id == MefDivision.division_id",
        secondaryjoin="MefDivision.id == Service.mef_division_id",
        viewonly=True,
        info={"label": N_("Services (tous MEF)"), "readOnly": True}
    )

    # Effectifs : champs calculés STOCKÉS (core/models/stored.py, architecture.md § 5.I) — colonnes
    # tenues à jour par l'ORM, donc triables, filtrables et regroupables au serveur. Calculés sans
    # les règles de lecture de l'utilisateur (un nombre d'élèves, pas leurs noms).
    @exposed(store=True, depends=("mef_links.forecast_student_count",))
    @property
    def total_forecast_student_count(self) -> int:
        return sum((link.forecast_student_count or 0) for link in self.mef_links)

    # Niveau de la classe (2026-12-31) : celui de ses MEF, quand ils sont tous du même niveau ; vide
    # sinon (classe à plusieurs niveaux, ou sans MEF). Lien stocké pour que la liste des classes se
    # regroupe par niveau au serveur, comme celle des MEF (« Services par classe »).
    @exposed(store=True, depends=("mef_links.mef_id", "mef_links.mef.ref_grade_id"),
             info={"label": N_("Niveau"), "resource": "ref_grades"})
    @property
    def ref_grade_id(self) -> Optional[int]:
        grades = {link.mef.ref_grade_id for link in self.mef_links if link.mef is not None}
        return grades.pop() if len(grades) == 1 else None

    @exposed(store=True, batch="_compute_student_counts", depends=("mef_links.mef_id", "students.mef_id"))
    @property
    def total_computed_student_count(self) -> int:
        """Élèves répartis dans la classe, tous MEF liés confondus — calculé par lot : une requête
        groupée pour toutes les classes à recalculer. Un élève rattaché à une classe a toujours un
        des MEF de cette classe (`Student._check_student_mef_matches_division`) : zéro, c'est une
        classe sans élève (point à traiter « Classes sans élève » du tableau de bord)."""
        return batch_value(self, "total_computed_student_count", 0)

    @classmethod
    def _compute_student_counts(cls, db: Session, records: list, fields: set) -> dict:
        """Élèves de chaque classe dont le MEF est un des MEF de la classe, en une requête groupée."""
        from sqlalchemy import and_, func, select

        from backend.app.modules.base_school.models.mef import MefDivision
        from backend.app.modules.base_school.models.student import Student

        ids = [division.id for division in records]
        counts: dict[Optional[int], int] = dict(db.execute(
            select(Student.division_id, func.count(Student.id))
            .join(MefDivision, and_(MefDivision.division_id == Student.division_id, MefDivision.mef_id == Student.mef_id))
            .where(Student.division_id.in_(ids))
            .group_by(Student.division_id)
        ).tuples().all()) if ids else {}
        return {"total_computed_student_count": {division.id: counts.get(division.id, 0) for division in records}}

    # Limites horaires (max_hours_per_day…), tirées de ResourceConstraint : ajoutées par le module
    # timetable_base.

    # _check_sts_code_uniqueness (unicité du code dans l'espace de noms de STS-web, partagé avec
    # les groupes) : ajouté par le module base_school_french.
