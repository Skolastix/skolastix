"""
Paramètres système du module timetable_base (grille horaire, horaires affichés) : déclarations et
contrôles, ajoutés au `SystemSetting` du socle (voir models/system_setting.py, specs/archive/plan_modularite.md
§ 5.12). L'énumération `SystemSettingKey` nomme aussi, pour le code de l'emploi du temps, les clés
déclarées par base_school (nommage des parties de classe et des groupes, année scolaire).
"""
import enum
from typing import TYPE_CHECKING, Any, Optional

from sqlalchemy import func

from backend.app.core.i18n import N_, _
from backend.app.core.models.system_setting import SystemSetting, declare_setting, declare_setting_section
from backend.app.core.modules import ModelExtension
from backend.app.modules.timetable_base.models.time_utils import day_of_week_label


class SystemSettingKey(str, enum.Enum):
    STANDARD_TIMESLOT_DURATION = "STANDARD_TIMESLOT_DURATION"
    FIRST_DAY_OF_THE_WEEK = "FIRST_DAY_OF_THE_WEEK"
    HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT = "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT"
    HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT = "HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT"
    PUBLIC_DISPLAY_HOURS_BY_SEQUENCE = "PUBLIC_DISPLAY_HOURS_BY_SEQUENCE"
    DIVISION_PART_NAME_HAS_DIV_CODE = "DIVISION_PART_NAME_HAS_DIV_CODE"
    DIVISION_PART_NAME_HAS_SUBJECT_CODE = "DIVISION_PART_NAME_HAS_SUBJECT_CODE"
    DIVISION_PART_NAME_SEPARATOR = "DIVISION_PART_NAME_SEPARATOR"
    DIVISION_PART_NAME_NUMBER_FORMAT = "DIVISION_PART_NAME_NUMBER_FORMAT"
    GROUP_NAME_HAS_DIV_CODE = "GROUP_NAME_HAS_DIV_CODE"
    GROUP_NAME_HAS_SUBJECT_CODE = "GROUP_NAME_HAS_SUBJECT_CODE"
    GROUP_NAME_SEPARATOR = "GROUP_NAME_SEPARATOR"
    GROUP_NAME_NUMBER_FORMAT = "GROUP_NAME_NUMBER_FORMAT"
    SCHOOL_YEAR = "SCHOOL_YEAR"


K = SystemSettingKey
# Options de la liste déroulante FIRST_DAY_OF_THE_WEEK — 1=lundi ... 7=dimanche, même convention
# que Timeslot.day_of_week (voir time_utils.day_of_week_label, seule source de vérité du libellé).
FIRST_DAY_OF_THE_WEEK_OPTIONS = [{"value": str(d), "label": day_of_week_label(d)} for d in range(1, 8)]
SETTINGS_SECTION_GRID = declare_setting_section("timetable_grid", N_("Grille horaire"), sequence=20)
_GRID: dict[str, Any] = {"section": SETTINGS_SECTION_GRID}
declare_setting(K.STANDARD_TIMESLOT_DURATION.value, N_("Durée minimale d'un créneau"), required=True, value_type="number",
                unit=N_("min"), min=1, default="30", help=N_("Pas de la grille horaire. L'assistant « Grille horaire » le règle avec la grille."), **_GRID)
declare_setting(K.FIRST_DAY_OF_THE_WEEK.value, N_("Premier jour de la semaine"), required=True,
                value_type="select", options=FIRST_DAY_OF_THE_WEEK_OPTIONS, default="1", **_GRID)
declare_setting(K.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT.value, N_("Récréation du matin"), value_type="time",
                help=N_("Heure de début de la récréation du matin."), **_GRID)
declare_setting(K.HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT.value, N_("Récréation de l'après-midi"), value_type="time",
                help=N_("Heure de début de la récréation de l'après-midi."), **_GRID)
# JSON généré par wizard_grid_settings.rpc_apply (voir _render_display_rows) : jamais éditable à la main.
declare_setting(K.PUBLIC_DISPLAY_HOURS_BY_SEQUENCE.value, N_("Horaires affichés par séquence"), read_only=True, value_type="json",
                unit=N_("séquences"),
                help=N_("Calculés par l'assistant « Grille horaire »."), **_GRID)
# Nommage des parties de classe et des groupes, année scolaire : déclarés par le module base_school
# (models/settings.py), placés à la suite de ceux-ci.


# Valeurs autorisées pour les paramètres de type "liste déroulante" (*_NUMBER_FORMAT) : voir le
# module base_school, qui les déclare.
from backend.app.modules.base_school.models.settings import (  # noqa: E402,F401
    NUMBER_FORMAT_ALPHABETIC,
    NUMBER_FORMAT_CHOICES,
    NUMBER_FORMAT_NUMERIC,
)


def standard_timeslot_duration(db) -> int:
    """
    Pas de la grille horaire (STANDARD_TIMESLOT_DURATION), en minutes : l'accesseur typé de ce
    paramètre, lu partout dans l'emploi du temps. Une valeur absente ou non numérique lève une
    ValueError (`SystemSettingTimetable.get_system_setting_value`, ci-dessous).
    """
    value = SystemSetting.get_system_setting_value(db, K.STANDARD_TIMESLOT_DURATION.value)
    # Jamais None : la surcharge de ce module refuse une valeur absente (ValueError).
    assert value is not None
    return int(value)


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SystemSettingExtension = SystemSetting
else:
    _SystemSettingExtension = ModelExtension


class SystemSettingTimetable(_SystemSettingExtension):
    __extends__ = SystemSetting

    @classmethod
    def get_system_setting_value(cls, db, key: str, **kwargs) -> Optional[str]:
        value = super().get_system_setting_value(db, key, **kwargs)
        if key == "STANDARD_TIMESLOT_DURATION":
            if not value or not value.isdigit():
                raise ValueError(_("Le paramètre système STANDARD_TIMESLOT_DURATION est manquant ou invalide."))
        return value

    # Paramètre sans lequel la grille horaire ne sait plus fonctionner : suppression interdite
    # (l'année scolaire l'est aussi, par le module base_school).
    _UNDELETABLE_KEYS = (
        SystemSettingKey.STANDARD_TIMESLOT_DURATION,
    )

    def delete(self, db, **kwargs):
        if self.key in self._UNDELETABLE_KEYS:
            raise ValueError(_("Il est impossible de supprimer le paramètre système '{key}'.", key=self.key))
        return super().delete(db, **kwargs)

    @classmethod
    def _validate_value_for_key(cls, db, key, value, bypass_grid_checks: bool = False, **kwargs):
        """Validation par clé, partagée entre create() et update() (toutes deux peuvent être le
        premier point d'écriture d'un réglage sans valeur par défaut, ex: les horaires de
        récréation). `bypass_grid_checks` : voir GridDaySettings/wizard_grid_settings — le wizard
        de paramétrage de grille applique pas -> jours -> récréations dans une seule transaction et
        assume les dépositionnements induits ; il désactive donc ces vérifications croisées
        (déjà refaites par ses propres étapes) plutôt que de se heurter à un état intermédiaire
        transitoirement incohérent."""
        key = key.value if hasattr(key, "value") else key
        # Avant le contrôle générique du type déclaré (liste 1 à 7) : son message (« valeurs
        # permises 1, 2, 3… ») dit moins bien ce qui est attendu que celui-ci.
        if key == SystemSettingKey.FIRST_DAY_OF_THE_WEEK.value:
            if not str(value).isdigit() or not (1 <= int(value) <= 7):
                raise ValueError(_("Le premier jour de la semaine doit être un entier compris entre 1 (lundi) et 7 (dimanche)."))
        super()._validate_value_for_key(db, key, value, bypass_grid_checks=bypass_grid_checks, **kwargs)
        if key in (
            SystemSettingKey.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT.value,
            SystemSettingKey.HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT.value,
        ) and not bypass_grid_checks:
            cls._validate_break_start(db, key, value)

    @classmethod
    def _validate_break_start(cls, db, key: str, value):
        if value is None or str(value) == "":
            return
        if not str(value).isdigit():
            raise ValueError(_("L'heure de début d'une récréation doit être un nombre de minutes après minuit."))
        minutes = int(value)

        from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
        duration = standard_timeslot_duration(db)
        min_start = db.query(func.min(GridDaySettings.hour_day_start_minutes_after_midnight)).filter(
            GridDaySettings.hour_day_start_minutes_after_midnight.isnot(None)
        ).scalar()
        max_end = db.query(func.max(GridDaySettings.hour_day_end_minutes_after_midnight)).filter(
            GridDaySettings.hour_day_end_minutes_after_midnight.isnot(None)
        ).scalar()
        if min_start is None or max_end is None:
            raise ValueError(_("Impossible de définir une récréation tant qu'aucune heure d'ouverture n'est saisie sur la grille horaire."))

        if minutes % duration != 0:
            raise ValueError(_("L'heure de la récréation doit être un multiple exact du pas horaire ({duration} min).", duration=duration))
        if minutes >= max_end:
            raise ValueError(_("L'heure de la récréation doit être antérieure à l'heure de fermeture la plus tardive de la grille."))

        if key == SystemSettingKey.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT.value:
            if minutes < min_start + duration:
                raise ValueError(_("La récréation du matin doit commencer au moins un pas horaire après l'heure d'ouverture la plus matinale de la grille."))
            afternoon = cls.get_system_setting_value(db, SystemSettingKey.HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT.value)
            if afternoon and afternoon.isdigit() and minutes >= int(afternoon):
                raise ValueError(_("La récréation du matin doit être strictement antérieure à la récréation de l'après-midi."))
        else:
            morning = cls.get_system_setting_value(db, SystemSettingKey.HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT.value)
            lower_bound = max(min_start, int(morning)) if morning and morning.isdigit() else min_start
            if minutes < lower_bound + duration:
                raise ValueError(_("La récréation de l'après-midi doit commencer au moins un pas horaire après l'heure d'ouverture la plus matinale et après la récréation du matin."))

    # Clés dont un changement invalide le cache ambiant de Timeslot._grid_context (voir
    # architecture.md §15.V) — pas horaire et horaires publics affichés par séquence.
    _GRID_CONTEXT_KEYS = (
        SystemSettingKey.STANDARD_TIMESLOT_DURATION.value,
        SystemSettingKey.PUBLIC_DISPLAY_HOURS_BY_SEQUENCE.value,
    )

    @classmethod
    def create(cls, db, vals: dict, *, bypass_grid_checks: bool = False, **kwargs):
        instance = super().create(db, vals, bypass_grid_checks=bypass_grid_checks, **kwargs)
        key = vals.get("key")
        # Clé passée en texte ou en membre de `SystemSettingKey`.
        if getattr(key, "value", key) in cls._GRID_CONTEXT_KEYS:
            from backend.app.modules.timetable_base.models.timeslot import Timeslot
            Timeslot.invalidate_grid_context(db)
        return instance

    def update(self, db, vals: dict, *, bypass_grid_checks: bool = False, **kwargs):
        if 'value' in vals and str(vals['value']) != str(self.value):
            # Contrôle de la valeur d'abord (comme avant), pour que l'invalidation du cache de la
            # grille ne parte jamais sur une valeur refusée.
            self._validate_value_for_key(db, self.key, vals['value'], bypass_grid_checks=bypass_grid_checks)
            if self.key in self._GRID_CONTEXT_KEYS:
                from backend.app.modules.timetable_base.models.timeslot import Timeslot
                Timeslot.invalidate_grid_context(db)

        if self.key == SystemSettingKey.STANDARD_TIMESLOT_DURATION and 'value' in vals and str(vals['value']) != str(self.value):
            from backend.app.modules.timetable_base.models.time_utils import (
                STANDARD_TIMESLOT_DURATION_MAX_MINUTES,
                STANDARD_TIMESLOT_DURATION_MIN_MINUTES,
            )
            new_val = str(vals['value'])
            if not new_val.isdigit() or not (STANDARD_TIMESLOT_DURATION_MIN_MINUTES <= int(new_val) <= STANDARD_TIMESLOT_DURATION_MAX_MINUTES):
                raise ValueError(
                    f"La durée standard d'un créneau doit être un entier compris entre "
                    f"{STANDARD_TIMESLOT_DURATION_MIN_MINUTES} et {STANDARD_TIMESLOT_DURATION_MAX_MINUTES} minutes."
                )

            old_duration = int(self.value) if self.value.isdigit() else 30
            new_duration = int(new_val)

            from backend.app.modules.timetable_base.models.course import Course

            # 1. Si on augmente la durée, on vérifie d'abord qu'aucun cours n'est placé sur un créneau qui deviendrait hors-grille
            #    (sauté si le wizard de grille assume déjà les dépositionnements induits — voir bypass_grid_checks)
            if new_duration > old_duration and not bypass_grid_checks:
                from backend.app.core.i18n import format_time
                from backend.app.modules.timetable_base.models.timeslot import Timeslot
                # On inspecte les cours qui ont un timeslot assigné
                for c in db.query(Course).join(Timeslot).filter(Course.timeslot_id != None).all():
                    if c.timeslot.minutes_from_midnight % new_duration != 0:
                        # Jamais une heure pleine ici (multiple de tout pas valide, diviseur de 60) :
                        # « 8h30 », comme avant (minutes_to_hours).
                        raise ValueError(_(
                            "Modification interdite : le cours (ID {id}) est positionné sur un créneau "
                            "({time}) qui n'est pas un multiple de {duration} minutes.",
                            id=c.id, time=format_time(c.timeslot.minutes_from_midnight, pad_hour=False), duration=new_duration,
                        ))

            # 2. Ensuite, on vérifie et on recalcule les offsets relatifs des cours enfants
            courses_with_offset = db.query(Course).filter(Course.parent_timeslot_offset > 0).all()
            for course in courses_with_offset:
                offset_minutes = course.parent_timeslot_offset * old_duration
                if offset_minutes % new_duration != 0:
                    if bypass_grid_checks:
                        continue
                    raise ValueError(
                        f"Modification interdite : le cours complexe (ID {course.id}) a un décalage de "
                        f"{offset_minutes} minutes, ce qui n'est pas un multiple de la nouvelle durée ({new_duration}m)."
                    )
                course.parent_timeslot_offset = offset_minutes // new_duration

        return super().update(db, vals, bypass_grid_checks=bypass_grid_checks, **kwargs)
