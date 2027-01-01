from typing import TYPE_CHECKING, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.timetable_base.models.classroom import Classroom


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code du site"), "placeholder": N_("ex: SITE_A")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom du site"), "placeholder": N_("ex: Site Principal")})
    # Couleur facultative, pour colorer les cours selon leur site sur la grille (spec.md BR-007, lot 5).
    color: Mapped[Optional[str]] = mapped_column(String(7), nullable=True, info={"label": N_("Couleur"), "type": "color", "placeholder": N_("ex: #0F766E")})

    # Relations de navigation
    classrooms: Mapped[list["Classroom"]] = relationship("Classroom", back_populates="site", info={"label": N_("Salles de classe")})


# Moment où un changement de site est permis entre deux sites (spec.md BR-007, règle 1) : à tout
# moment, ou seulement quand une pause (récréation, césure de midi) sépare les deux cours.
CHANGE_MOMENT_ANYTIME = "anytime"
CHANGE_MOMENT_BREAKS = "breaks"
CHANGE_MOMENT_OPTIONS = [
    {"value": CHANGE_MOMENT_ANYTIME, "label": N_("À tout moment")},
    {"value": CHANGE_MOMENT_BREAKS, "label": N_("Aux pauses")},
]


class SiteTravelTime(Base):
    """
    Temps de trajet entre deux sites (spec.md §8b) : une seule ligne par couple, valable dans les
    deux sens. Les deux sites sont rangés dans l'ordre de leurs identifiants à l'enregistrement
    (contrainte `from_site_id < to_site_id`), quel que soit l'ordre de saisie : l'écran parle de
    « Site A » et « Site B », jamais de départ et d'arrivée.
    """
    __tablename__ = "site_travel_times"
    # Jamais dupliqué seul (architecture.md § 15.AM) : l'unicité porte sur le couple de sites.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_site_id: Mapped[int] = mapped_column(Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Site A")})
    to_site_id: Mapped[int] = mapped_column(Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Site B")})
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15, info={"label": N_("Durée (min)"), "min": 0, "max": 180, "help": N_("Temps minimal entre deux cours qui se suivent, l'un sur chaque site, dans un sens comme dans l'autre. 0 : pas de délai.")})
    teacher_change_moment: Mapped[str] = mapped_column(String(10), nullable=False, default=CHANGE_MOMENT_ANYTIME, server_default=CHANGE_MOMENT_ANYTIME, info={
        "label": N_("Changement des enseignants"), "type": "select", "options": CHANGE_MOMENT_OPTIONS,
        "help": N_("« Aux pauses » : un enseignant ne change de site entre ces deux sites que si une récréation ou la césure de midi sépare ses deux cours."),
    })
    division_change_moment: Mapped[str] = mapped_column(String(10), nullable=False, default=CHANGE_MOMENT_ANYTIME, server_default=CHANGE_MOMENT_ANYTIME, info={
        "label": N_("Changement des classes"), "type": "select", "options": CHANGE_MOMENT_OPTIONS,
        "help": N_("« Aux pauses » : une classe ne change de site entre ces deux sites que si une récréation ou la césure de midi sépare ses deux cours."),
    })

    # Relations de navigation
    from_site: Mapped[Optional["Site"]] = relationship("Site", foreign_keys=[from_site_id])
    to_site: Mapped[Optional["Site"]] = relationship("Site", foreign_keys=[to_site_id])

    # La paire est rangée dans l'ordre des identifiants avant toute écriture (`_order_sites`, appelé
    # par create() et update(), par où passent la route générique, l'import et les listes intégrées)
    # et la base refuse une paire non rangée (CHECK `check_travel_site_order`) : la règle d'unicité
    # sur la paire rangée vaut donc dans les deux sens (A→B puis B→A : même ligne). Plus de contrôle
    # écrit à la main avant l'écriture (décision n° 18 du suivi de l'audit, 2026-12-30) : la base
    # refuse le doublon, avec ce message (core/models/unique.py), même entre deux écritures simultanées.
    _unique = [
        ("uq_site_travel_pair", ("from_site_id", "to_site_id"),
         N_("Un temps de trajet existe déjà entre ces deux sites : il vaut dans les deux sens.")),
    ]
    __table_args__ = (
        CheckConstraint("from_site_id < to_site_id", name="check_travel_site_order"),
    )

    @staticmethod
    def _order_sites(vals: dict, current: Optional["SiteTravelTime"] = None) -> None:
        """Range les deux sites dans l'ordre de leurs identifiants ; refuse un couple d'un seul site."""
        a = vals.get("from_site_id", current.from_site_id if current else None)
        b = vals.get("to_site_id", current.to_site_id if current else None)
        if a is None or b is None:
            return
        if a == b:
            raise ValueError(_("Un temps de trajet relie deux sites différents."))
        vals["from_site_id"], vals["to_site_id"] = min(a, b), max(a, b)

    @classmethod
    def create(cls, db: Session, vals: dict):
        vals = dict(vals)
        cls._order_sites(vals)
        return super().create(db, vals)

    def update(self, db: Session, vals: dict):
        vals = dict(vals)
        self._order_sites(vals, self)
        return super().update(db, vals)

    @constrains("teacher_change_moment", "division_change_moment")
    def _validate_change_moments(self, db: Session):
        allowed = {CHANGE_MOMENT_ANYTIME, CHANGE_MOMENT_BREAKS}
        if self.teacher_change_moment not in allowed or self.division_change_moment not in allowed:
            raise ValueError(_("Moment de changement inconnu (attendu : à tout moment ou aux pauses)."))
