from typing import Optional

from sqlalchemy import Integer, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.app.core.i18n import N_
from backend.app.core.models.base import Base, mark_as_copy


class RefGrade(Base):
    """
    Niveau de formation (ex: 6ème, 5ème, ..., Terminale) — frontière de mutualisation de
    l'effectif réduit entre Service de MEF différents (voir Service._reduced_pool_services,
    spec.md « Mutualisation de l'effectif réduit ») : deux MEF de niveaux différents ne
    mutualisent jamais, même rattachés à la même discipline ou au même Alignment.
    """
    __tablename__ = "ref_grades"
    # Ordre de scolarité (6EME, 5EME… TERMINALE), pas l'ordre alphabétique : celui des listes, et
    # celui d'un lien vers un niveau trié ou regroupé (core/models/base.py::name_order_keys) — par
    # exemple les colonnes d'un tableau croisé rangées par niveau (architecture.md § 15.L).
    __default_order__ = "sequence, name"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, info={"copy": mark_as_copy, "label": N_("Niveau")})
    # Rang dans la scolarité, croissant (le `sequence` d'Odoo) ; un niveau créé sans rang se range
    # après les autres (voir create()).
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", info={"label": N_("Ordre"), "min": 0})
    # Plafond de vœux de spécialité pour ce niveau (voir StudentSpecialtyChoice, student.py) — NULL
    # (défaut) signifie que ce niveau n'est pas concerné par les enseignements de spécialité (ex:
    # 6ème). 3 pour un niveau Première, 2 pour un niveau Terminale, selon le référentiel officiel.
    # Piloté par un champ explicite plutôt que déduit de `name` (texte libre saisi par
    # l'établissement, non fiable pour une règle métier).
    specialty_choice_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=None, info={"label": N_("Plafond de vœux de spécialité"), "min": 1, "max": 10})

    # create() (préférences d'affectation par niveau créées pour chaque enseignant) : ajouté par le
    # module timetable_preparation.

    @classmethod
    def create(cls, db: Session, vals: dict, **kwargs):
        """Un niveau créé sans rang se range après les autres, de dix en dix comme les rangs livrés."""
        if not vals.get("sequence"):
            highest = db.execute(select(func.max(cls.sequence))).scalar() or 0
            vals = {**vals, "sequence": highest + 10}
        return super().create(db, vals, **kwargs)
