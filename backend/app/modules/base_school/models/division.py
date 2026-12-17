from datetime import date, datetime, time
from typing import Optional, Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, false as sa_false
from sqlalchemy.orm import relationship, Session
from backend.app.models.base import Base, related_field, exposed, constrains

class Division(Base):
    __tablename__ = "divisions"

    # Action « Imprimer l'emploi du temps » : ajoutée par le module timetable_base.

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False, info={"label": "Code de la classe", "placeholder": "ex: 6EME_A"})
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": "Nom de la classe", "placeholder": "ex: 6ème A"})
    student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, info={"label": "Nombre d'élèves", "min": 1, "max": 50})
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#CCCCCC", info={"label": "Couleur", "type": "color", "placeholder": "ex: #3498DB"})
    # is_excluded_from_sts : ajouté par le module timetable_french (exclusion de la remontée STS).

    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": "Établissement"})
    main_teacher_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True, info={"label": "Professeur principal"})
    # preferred_classroom_id : ajouté par le module timetable_base.

    # Relations de navigation
    school: Mapped[Optional["School"]] = relationship("School")
    main_teacher: Mapped[Optional["Teacher"]] = relationship("Teacher", foreign_keys=[main_teacher_id])
    mef_links: Mapped[list["MefDivision"]] = relationship(
        "MefDivision", back_populates="division", passive_deletes="all",
        info={
            "label": "Effectifs par MEF",
            "widget": "many2many_ordered_list",
            "widgetParams": {
                "pickResource": "mefs",
                "pickField": "mef_id",
                "parentField": "division_id",
                "columns": [
                    {"key": "mef_id", "label": "MEF"},
                    {"key": "forecast_student_count", "label": "Effectif prévu", "editable": True},
                    {"key": "computed_student_count", "label": "Effectif calculé"}
                ]
            }
        }
    )
    partitions: Mapped[list["Partition"]] = relationship("Partition", back_populates="division", passive_deletes="all", info={"label": "Partitions"})
    students: Mapped[list["Student"]] = relationship("Student", back_populates="division", info={"label": "Élèves"})

    # Raccourci en lecture seule vers les MEF liés (la gestion réelle du lien passe par mef_links/MefDivision)
    mefs: Mapped[list["Mef"]] = relationship("Mef", secondary="mef_divisions", viewonly=True, info={"label": "MEF liés"})

    # Raccourci en lecture seule vers tous les Service de tous les MEF liés à cette classe
    # (traverse Division -> MefDivision -> Service en un seul saut, sans dépendre d'un seul MEF)
    services: Mapped[list["Service"]] = relationship(
        "Service",
        secondary="mef_divisions",
        primaryjoin="Division.id == MefDivision.division_id",
        secondaryjoin="MefDivision.id == Service.mef_division_id",
        viewonly=True,
        info={"label": "Services (tous MEF)", "readOnly": True}
    )

    @exposed
    @property
    def total_forecast_student_count(self) -> int:
        return sum((link.forecast_student_count or 0) for link in self.mef_links)

    @exposed
    @property
    def total_computed_student_count(self) -> int:
        return sum((link.computed_student_count or 0) for link in self.mef_links)

    # Limites horaires (max_hours_per_day…), tirées de ResourceConstraint : ajoutées par le module
    # timetable_base.

    # _check_sts_code_uniqueness (unicité du code dans l'espace de noms de STS-web, partagé avec
    # les groupes) : ajouté par le module base_school_french.
