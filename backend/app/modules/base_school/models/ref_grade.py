from typing import Optional
from sqlalchemy.orm import Mapped, mapped_column, Session
from sqlalchemy import Integer, String
from backend.app.core.models.base import Base, mark_as_copy
from backend.app.core.i18n import N_


class RefGrade(Base):
    """
    Niveau de formation (ex: 6ème, 5ème, ..., Terminale) — frontière de mutualisation de
    l'effectif réduit entre Service de MEF différents (voir Service._reduced_pool_services,
    spec.md « Mutualisation de l'effectif réduit ») : deux MEF de niveaux différents ne
    mutualisent jamais, même rattachés à la même discipline ou au même Alignment.
    """
    __tablename__ = "ref_grades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Niveau")})
    # Plafond de vœux de spécialité pour ce niveau (voir StudentSpecialtyChoice, student.py) — NULL
    # (défaut) signifie que ce niveau n'est pas concerné par les enseignements de spécialité (ex:
    # 6ème). 3 pour un niveau Première, 2 pour un niveau Terminale, selon le référentiel officiel.
    # Piloté par un champ explicite plutôt que déduit de `name` (texte libre saisi par
    # l'établissement, non fiable pour une règle métier).
    specialty_choice_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None, info={"label": N_("Plafond de vœux de spécialité"), "min": 1, "max": 10})

    # create() (préférences d'affectation par niveau créées pour chaque enseignant) : ajouté par le
    # module timetable_preparation.
