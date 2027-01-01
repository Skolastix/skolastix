from typing import TYPE_CHECKING, Optional

from sqlalchemy import Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.school import School


class TrmdBudget(Base):
    __tablename__ = "trmd_budgets"
    # Jamais dupliqué seul (architecture.md § 15.AM) : l'unicité porte sur le couple établissement/discipline.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    discipline_id: Mapped[int] = mapped_column(Integer, ForeignKey("disciplines.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Discipline")})
    allocated_hp: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, info={"label": N_("Heures Postes (HP)"), "min": 0.0, "max": 1000.0, "step": "0.5"}) # Heures Postes
    allocated_hsa: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, info={"label": N_("Heures Supp. Annuelles (HSA)"), "min": 0.0, "max": 1000.0, "step": "0.5"}) # Heures Supplémentaires Annuelles
    allocated_posts: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, info={"label": N_("Postes budgétés (ETP)"), "min": 0.0, "max": 100.0, "step": "0.1"}) # ETP

    # Un budget par discipline et par établissement.
    _unique = [
        ("uq_school_discipline_budget", ("school_id", "discipline_id"),
         N_("Un budget existe déjà pour cette discipline dans cet établissement.")),
    ]

    # Relations de navigation
    school: Mapped[Optional["School"]] = relationship("School")
    discipline: Mapped[Optional["Discipline"]] = relationship("Discipline", back_populates="trmd_budgets")
