"""
Périodes de l'année (semestres, trimestres…) et règles de leur calendrier (spec.md, « Périodes » ;
architecture.md § 10.E).

Les périodes d'un même **type** et d'un même **établissement** forment un calendrier : elles se
suivent **sans trou ni chevauchement**, la première commence à la rentrée des élèves et la dernière
finit à leur sortie (dates de la fiche établissement, quand elles sont renseignées). Ces règles
étaient tenues par le seul écran « Calendrier des périodes » ; elles le sont désormais par le serveur
(audit d'architecture, GEN-6 point 1), quel que soit le chemin d'écriture : route générique, import,
assistant IA.

Conséquence : un calendrier de plusieurs périodes ne se modifie pas ligne à ligne (couper une
période en deux, c'est raccourcir l'une et créer l'autre, deux écritures dont la première laisse un
trou). Il s'enregistre en une fois par `PeriodType.set_calendar`, qui suspend le contrôle pendant
ses écritures (`period_calendar_batch`) et le fait une seule fois à la fin, dans la même transaction.
"""
from contextlib import contextmanager
from datetime import date, timedelta
from typing import TYPE_CHECKING, Iterator, Optional

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from backend.app.core.i18n import N_, _, format_date
from backend.app.core.models.base import Base, constrains, mark_as_copy

if TYPE_CHECKING:  # annotations seulement : pas d'import circulaire à l'exécution
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.base_school.models.school import School

# Attribut de session (pas `db.info`) : `sudo()` recopie les attributs de la session de l'utilisateur
# dans la session système où tournent les contrôles (core/system_mode.py::_copy_ambient_flags).
CALENDAR_BATCH_FLAG = "skolastix_period_calendar_batch"


@contextmanager
def period_calendar_batch(db: Session) -> Iterator[None]:
    """
    Suspend le contrôle de continuité le temps d'écrire tout un calendrier (suppressions,
    modifications, créations) : les états intermédiaires sont forcément troués. L'appelant contrôle
    le résultat à la sortie (`check_period_calendar`), avant la fin de la transaction.
    """
    previous = getattr(db, CALENDAR_BATCH_FLAG, False)
    setattr(db, CALENDAR_BATCH_FLAG, True)
    try:
        yield
    finally:
        setattr(db, CALENDAR_BATCH_FLAG, previous)


def in_period_calendar_batch(db: Session) -> bool:
    return bool(getattr(db, CALENDAR_BATCH_FLAG, False))


def check_period_calendar(db: Session, period_type_id: Optional[int], school_id: Optional[int]) -> None:
    """
    Contrôle le calendrier d'un type de période pour un établissement ; `ValueError` au premier
    défaut. Un calendrier vide est valide (le type n'est pas utilisé par cet établissement). Sans
    dates de rentrée et de sortie sur la fiche établissement, seule la continuité est contrôlée.

    `db` doit voir toutes les lignes (mode système) : une période cachée à l'utilisateur compte
    aussi dans le calendrier.
    """
    if period_type_id is None or school_id is None:
        return
    periods = (
        db.query(Period)
        .filter(Period.period_type_id == period_type_id, Period.school_id == school_id)
        .order_by(Period.start_date, Period.id)
        .all()
    )
    if not periods:
        return
    for period in periods:
        if period.start_date > period.end_date:
            raise ValueError(_(
                "La période « {name} » se termine ({end}) avant de commencer ({start}).",
                name=period.name, start=format_date(period.start_date), end=format_date(period.end_date),
            ))
    for previous, current in zip(periods, periods[1:]):
        expected = previous.end_date + timedelta(days=1)
        if current.start_date > expected:
            raise ValueError(_(
                "Trou dans le calendrier des périodes : rien entre la fin de « {previous} » ({end}) et le "
                "début de « {next} » ({start}). Les périodes d'un même type se suivent sans trou ni "
                "chevauchement ; modifiez le calendrier depuis Paramètres › Calendrier › Périodes.",
                previous=previous.name, next=current.name,
                end=format_date(previous.end_date), start=format_date(current.start_date),
            ))
        if current.start_date < expected:
            raise ValueError(_(
                "Les périodes « {previous} » et « {next} » se chevauchent. Les périodes d'un même type se "
                "suivent sans trou ni chevauchement ; modifiez le calendrier depuis Paramètres › "
                "Calendrier › Périodes.",
                previous=previous.name, next=current.name,
            ))

    from backend.app.modules.base_school.models.school import School

    school = db.get(School, school_id)
    if not school or not school.student_start_date or not school.student_end_date:
        return
    if periods[0].start_date != school.student_start_date:
        raise ValueError(_(
            "La première période (« {name} ») doit commencer à la rentrée des élèves, le {date}.",
            name=periods[0].name, date=format_date(school.student_start_date),
        ))
    if periods[-1].end_date != school.student_end_date:
        raise ValueError(_(
            "La dernière période (« {name} ») doit finir à la sortie des élèves, le {date}.",
            name=periods[-1].name, date=format_date(school.student_end_date),
        ))


def align_period_calendars(db: Session, school, start: Optional[date], end: Optional[date]) -> None:
    """
    Les dates de rentrée ou de sortie d'un établissement ont changé : le début de la première période
    et la fin de la dernière de chaque type les suivent (comme le faisait l'écran), puis chaque
    calendrier déplacé est contrôlé — un déplacement qui viderait une période est refusé. Un
    calendrier que rien ne déplace n'est pas contrôlé ici : enregistrer la fiche établissement sans
    toucher à ses dates ne doit pas buter sur un calendrier ancien. `db` : session système (la règle
    écrit ce qu'elle exige, pas ce que l'utilisateur pourrait écrire lui-même).
    """
    if not start or not end:
        return
    type_ids = [
        row[0] for row in db.query(Period.period_type_id).filter(Period.school_id == school.id).distinct().all()
    ]
    moved = []
    with period_calendar_batch(db):
        for type_id in type_ids:
            periods = (
                db.query(Period)
                .filter(Period.period_type_id == type_id, Period.school_id == school.id)
                .order_by(Period.start_date, Period.id)
                .all()
            )
            if periods[0].start_date != start:
                periods[0].update(db, {"start_date": start})
                moved.append(type_id)
            if periods[-1].end_date != end:
                periods[-1].update(db, {"end_date": end})
                moved.append(type_id)
    for type_id in dict.fromkeys(moved):
        check_period_calendar(db, type_id, school.id)


class Period(Base):
    __tablename__ = "periods"
    # Code unique par type et par établissement (et non plus dans toute la base, audit GEN-6) : l'écran
    # propose P1, P2… pour chaque calendrier. Une base existante a reçu un index unique de ce nom
    # (base_school 1.12.0), une base neuve reçoit la contrainte : même nom, même effet
    # (core/models/unique.py).
    _unique = [
        ("uq_periods_type_school_code", ("period_type_id", "school_id", "code"),
         N_("Une période de ce calendrier porte déjà ce code.")),
    ]

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_type_id: Mapped[int] = mapped_column(Integer, ForeignKey("period_types.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Type de Période")})
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, info={"label": N_("Établissement")})
    code: Mapped[str] = mapped_column(String(10), index=True, nullable=False, info={"copy": mark_as_copy, "label": N_("Code de la période"), "placeholder": N_("ex: S1")})
    name: Mapped[str] = mapped_column(String(100), nullable=False, info={"label": N_("Nom de la période"), "placeholder": N_("ex: Semestre 1")})
    start_date: Mapped[date] = mapped_column(Date, nullable=False, info={"label": N_("Date de début")})
    end_date: Mapped[date] = mapped_column(Date, nullable=False, info={"label": N_("Date de fin")})

    # Relations de navigation
    period_type: Mapped[Optional["PeriodType"]] = relationship("PeriodType", back_populates="periods")
    school: Mapped[Optional["School"]] = relationship("School")

    @constrains("period_type_id", "school_id", "start_date", "end_date")
    def _check_calendar_continuity(self, db: Session):
        """Après une création ou une modification : le calendrier de la période reste continu, de
        la rentrée à la sortie. Une période qui change de type ou d'établissement quitte un
        calendrier : celui-là ne peut pas être contrôlé ici (ancienne valeur déjà remplacée) ; passer
        par `PeriodType.set_calendar` pour déplacer des périodes."""
        if in_period_calendar_batch(db):
            return
        check_period_calendar(db, self.period_type_id, self.school_id)

    def delete(self, db: Session):
        """Supprimer une période ne doit pas laisser de trou : le reste du calendrier est contrôlé —
        sauf si l'établissement ou le type de période est lui-même en cours de suppression (cascade),
        ou pendant `set_calendar`."""
        period_type_id, school_id = self.period_type_id, self.school_id
        parent_deleted = any(
            getattr(parent, "_via_crud_mixin_delete", False) for parent in (self.school, self.period_type) if parent is not None
        )
        result = super().delete(db)
        if not parent_deleted and not in_period_calendar_batch(db):
            from backend.app.core.system_mode import sudo

            with sudo(db) as sdb:  # mode système délibéré : le calendrier compte aussi les périodes que l'utilisateur ne voit pas
                check_period_calendar(sdb, period_type_id, school_id)
        return result
