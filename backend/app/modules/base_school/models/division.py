from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, false as sa_false
from sqlalchemy.orm import relationship, Session
from backend.app.core.models.base import Base, batch_value, related_field, exposed, constrains, mark_as_copy
from backend.app.core.i18n import N_

class Division(Base):
    __tablename__ = "divisions"

    # Action « Imprimer l'emploi du temps » : ajoutée par le module timetable_base.

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la classe"), "placeholder": N_("ex: 6EME_A")})
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Nom de la classe"), "placeholder": N_("ex: 6ème A")})
    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": N_("Nombre d'élèves"), "min": 1, "max": 50})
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

    @exposed
    @property
    def total_forecast_student_count(self) -> int:
        return sum((link.forecast_student_count or 0) for link in self.mef_links)

    @exposed(batch="_compute_student_counts")
    @property
    def total_computed_student_count(self) -> int:
        """Élèves répartis dans la classe, tous MEF liés confondus — calculé par lot (audit BACK-2) :
        une requête groupée pour toute une liste de classes, au lieu d'une par lien MEF."""
        return batch_value(self, "total_computed_student_count", 0)

    @classmethod
    def _compute_student_counts(cls, db: Session, records: list, fields: set) -> dict:
        from backend.app.modules.base_school.models.mef import MefDivision

        counts = MefDivision.student_counts(db, [division.id for division in records])
        return {"total_computed_student_count": {
            division.id: sum(counts.get((division.id, link.mef_id), 0) for link in division.mef_links)
            for division in records
        }}

    # Limites horaires (max_hours_per_day…), tirées de ResourceConstraint : ajoutées par le module
    # timetable_base.

    # _check_sts_code_uniqueness (unicité du code dans l'espace de noms de STS-web, partagé avec
    # les groupes) : ajouté par le module base_school_french.
