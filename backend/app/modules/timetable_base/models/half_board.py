"""
Demi-pension (spec.md BR-006 et §0ter) : les services de repas de l'établissement, à heures fixes,
et ses deux paramètres système : le mode d'évaluation des classes (commun avec les sites
distants, BR-007) et l'équilibrage des services.

Un service ne référence pas de créneau (`Timeslot`) : un créneau est un couple (jour, heure), alors
qu'un service est ouvert plusieurs jours. Il se décrit donc comme un cours, par un début et une durée
en minutes, multiples du pas horaire, plus la liste de ses jours. Les contrôles de conformité à la
grille (pas horaire, heures d'ouverture) sont réunis dans `service_problems`, appelée à la saisie, par
l'assistant « Grille horaire » (avec la grille qu'il s'apprête à appliquer) et avant tout calcul.
"""
from typing import Optional

from sqlalchemy import JSON, Boolean, Integer, String
from sqlalchemy import true as sa_true
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.app.core.i18n import N_, _
from backend.app.core.models.base import Base, constrains, exposed, zero_if_null
from backend.app.core.models.system_setting import SystemSetting, declare_setting, declare_setting_section
from backend.app.modules.timetable_base.models.time_utils import day_of_week_label


def format_minutes_as_hhmm(minutes: int) -> str:
    return f"{minutes // 60}h{minutes % 60:02d}"


DAY_OPTIONS = [{"value": d, "label": day_of_week_label(d)} for d in range(1, 8)]

# Mode d'évaluation des classes (BR-006, « Deux modes d'évaluation des classes »).
EVALUATION_MODE_AUTO = "auto"
EVALUATION_MODE_DIVISION = "division"
EVALUATION_MODE_STUDENTS = "students"
EVALUATION_MODE_OPTIONS = [
    {"value": EVALUATION_MODE_AUTO, "label": N_("Automatique")},
    {"value": EVALUATION_MODE_DIVISION, "label": N_("Par classe")},
    {"value": EVALUATION_MODE_STUDENTS, "label": N_("Par élèves")},
]

# Paramètres système de la demi-pension (spec.md §0ter), communs à toute la base : les services
# n'appartiennent à aucun établissement. En position « Automatique », le mode s'évalue pourtant
# établissement par établissement (voir timetable_solver, half_board_collection.py).
# Commun à la demi-pension (BR-006) et aux sites distants (BR-007), qui posent la même question
# (les élèves sont-ils répartis dans les groupes ?) : nommé CLASS_EVALUATION_MODE jusqu'à la
# version 1.9.0 de timetable_base (migration v1_9_0).
SETTINGS_SECTION_HALF_BOARD_SITES = declare_setting_section("half_board_sites", N_("Demi-pension et sites"), sequence=50)
CLASS_EVALUATION_MODE = declare_setting(
    "CLASS_EVALUATION_MODE", N_("Mode d'évaluation des classes"),
    required=True, value_type="select", options=EVALUATION_MODE_OPTIONS, after=["PUBLIC_DISPLAY_HOURS_BY_SEQUENCE"],
    section=SETTINGS_SECTION_HALF_BOARD_SITES, default=EVALUATION_MODE_AUTO,
    help=N_("Pour la demi-pension et les sites distants : raisonner sur la classe entière, ou sur les élèves de chaque groupe. Automatique : décidé établissement par établissement."),
)
HALF_BOARD_BALANCE = declare_setting(
    "HALF_BOARD_BALANCE", N_("Équilibrer automatiquement les services"),
    required=True, value_type="boolean", after="CLASS_EVALUATION_MODE",
    section=SETTINGS_SECTION_HALF_BOARD_SITES, default="true",
)
# Valeurs d'une base neuve (hooks.py) et de la migration 1.8.0 ; aussi le repli d'une lecture sans ligne.
HALF_BOARD_SETTING_DEFAULTS = [(CLASS_EVALUATION_MODE, EVALUATION_MODE_AUTO), (HALF_BOARD_BALANCE, "true")]


def class_evaluation_setting(db: Session) -> str:
    """Position du réglage « mode d'évaluation des classes » : auto, division ou students."""
    value = SystemSetting.get_system_setting_value(db, CLASS_EVALUATION_MODE)
    return value if value in (EVALUATION_MODE_AUTO, EVALUATION_MODE_DIVISION, EVALUATION_MODE_STUDENTS) else EVALUATION_MODE_AUTO


def half_board_balance_enabled(db: Session) -> bool:
    """Réglage « équilibrer automatiquement les services » (activé sans valeur enregistrée)."""
    return SystemSetting.get_system_setting_value(db, HALF_BOARD_BALANCE) != "false"


class HalfBoardService(Base):
    __tablename__ = "half_board_services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False, info={"label": N_("Libellé"), "placeholder": N_("ex : 1er service")})
    start_minutes_after_midnight: Mapped[int] = mapped_column(Integer, nullable=False, info={
        "label": N_("Début"), "widget": "timeslot_picker",
    })
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, info={
        "label": N_("Durée"), "type": "duration", "max": 600,
    })
    days_of_week: Mapped[list] = mapped_column(JSON, nullable=False, default=lambda: [1, 2, 3, 4, 5], info={
        "label": N_("Jours"), "type": "multiselect", "options": DAY_OPTIONS, "python_type": lambda: list[int],
        "help": N_("Un jour sans aucun service n'est pas soumis à la règle de demi-pension."),
    })
    for_divisions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={
        "label": N_("Pour les classes"),
    })
    for_teachers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=sa_true(), info={
        "label": N_("Pour les enseignants"),
    })
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, info={
        "label": N_("Capacité (élèves)"), "min": 1,
        "help": N_("Nombre maximal d'élèves accueillis par ce service. Vide : pas de limite."),
    })

    __default_order__ = "start_minutes_after_midnight"

    # Même calcul en Python et en SQL (`hybrid_property`) : l'heure de fin se trie et se filtre au
    # serveur (architecture.md § 5.I).
    @exposed
    @hybrid_property
    def end_minutes_after_midnight(self) -> int:
        return zero_if_null(self.start_minutes_after_midnight) + zero_if_null(self.duration_minutes)

    @exposed
    @property
    def display_name(self) -> str:
        start = format_minutes_as_hhmm(self.start_minutes_after_midnight or 0)
        end = format_minutes_as_hhmm(self.end_minutes_after_midnight)
        return f"{self.name} ({start}–{end})"

    # Champ calculé STOCKÉ (core/models/stored.py) : filtrable au serveur (point à traiter du tableau
    # de bord). Il dépend aussi de la grille — heures d'ouverture des jours (`GridDaySettings`) et pas
    # horaire (paramètre système) — : toute écriture de ces deux modèles recalcule tous les services
    # (quelques lignes).
    @exposed(store=True, info={"label": N_("Conforme à la grille"), "readOnly": True},
             depends=("start_minutes_after_midnight", "duration_minutes", "days_of_week", "for_divisions", "for_teachers"),
             depends_models=("GridDaySettings", "SystemSetting"))
    @property
    def is_conform(self) -> bool:
        """Faux quand un changement de grille a rendu le service non conforme (tableau de bord)."""
        from sqlalchemy.orm import object_session
        session = object_session(self)
        return not session or not service_problems(session, self)

    @constrains()
    def _check_conformity(self, db: Session):
        problems = service_problems(db, self)
        if problems:
            raise ValueError(problems[0])


def service_problems(db: Session, service, step: Optional[int] = None, opening_by_day: Optional[dict] = None) -> list[str]:
    """
    Ce qui rend un service non conforme, en clair (liste vide = conforme). `step` et
    `opening_by_day` ({jour: (ouverture, fermeture) ou None}) permettent de tester une grille qui
    n'est pas encore appliquée (assistant « Grille horaire ») ; par défaut, la grille en base.
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings

    name = service.name or _("Service")
    problems = []
    start = service.start_minutes_after_midnight
    duration = service.duration_minutes
    days = list(service.days_of_week or [])
    if start is None or duration is None:
        return [_("Le service « {name} » doit avoir un début et une durée.", name=name)]
    if duration <= 0:
        problems.append(_("La durée du service « {name} » doit être strictement positive.", name=name))
    if not days:
        problems.append(_("Le service « {name} » doit être ouvert au moins un jour.", name=name))
    if any(not isinstance(d, int) or d < 1 or d > 7 for d in days):
        problems.append(_("Les jours du service « {name} » doivent être compris entre 1 (lundi) et 7 (dimanche).", name=name))
    if not service.for_divisions and not service.for_teachers:
        problems.append(_("Le service « {name} » doit accueillir les classes, les enseignants, ou les deux.", name=name))
    if step is None:
        raw_step = SystemSetting.get_system_setting_value(db, "STANDARD_TIMESLOT_DURATION")
        step = int(raw_step) if raw_step else None
    if step and (start % step or duration % step):
        problems.append(_("Le début et la durée du service « {name} » doivent être des multiples du pas horaire ({step} minutes).", name=name, step=step))
    if opening_by_day is None:
        opening_by_day = {
            row.day_of_week: (row.hour_day_start_minutes_after_midnight, row.hour_day_end_minutes_after_midnight)
            if row.hour_day_start_minutes_after_midnight is not None else None
            for row in db.query(GridDaySettings).all()
        }
    for day in sorted({d for d in days if isinstance(d, int) and 1 <= d <= 7}):
        opening = opening_by_day.get(day)
        if not opening:
            problems.append(_("Le service « {name} » est ouvert le {day}, jour où l'établissement est fermé.", name=name, day=day_of_week_label(day).lower()))
        elif start < opening[0] or start + duration > opening[1]:
            problems.append(_("Le service « {name} » déborde des heures d'ouverture du {day}.", name=name, day=day_of_week_label(day).lower()))
    return problems


def non_conforming_services(db: Session, step: Optional[int] = None, opening_by_day: Optional[dict] = None) -> list[tuple]:
    """(service, problèmes) pour chaque service non conforme — pour l'assistant « Grille horaire »
    (grille à appliquer) et le refus de démarrer un calcul (grille en base)."""
    result = []
    for service in db.query(HalfBoardService).all():
        problems = service_problems(db, service, step=step, opening_by_day=opening_by_day)
        if problems:
            result.append((service, problems))
    return result


def assert_half_board_services_conform(db: Session) -> None:
    """
    Avant un calcul automatique de placement (spec.md §0ter) : tant qu'un service est non
    conforme à la grille (pas horaire changé, heures d'ouverture réduites), le calcul refuse de
    démarrer, avec un message qui le nomme — le logiciel ne l'ignore pas en silence et ne le recale
    pas d'office.
    """
    impacted = non_conforming_services(db)
    if not impacted:
        return
    details = " ".join(problems[0] for _service, problems in impacted)
    raise ValueError(_(
        "Le calcul ne peut pas démarrer : {count} service(s) de demi-pension ne sont pas conformes à la "
        "grille horaire. {details} Corrigez-les dans Paramètres › Demi-pension.",
        count=len(impacted), details=details,
    ))
