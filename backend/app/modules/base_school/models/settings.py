"""
Paramètres système du module `base_school` : année scolaire et nommage automatique des parties de
classe et des groupes. Déclarations et contrôles ajoutés au `SystemSetting` du socle (voir
models/system_setting.py, architecture.md § 28.I).

Place dans la liste : après les paramètres de la grille horaire quand le module timetable_base est
présent (ancre `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE`), en tête sinon — l'ordre d'avant les modules.
"""
from typing import TYPE_CHECKING, Any

from backend.app.core.i18n import N_, _
from backend.app.core.models.system_setting import SystemSetting, declare_setting, declare_setting_section
from backend.app.core.modules import ModelExtension

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SystemSettingExtension = SystemSetting
else:
    _SystemSettingExtension = ModelExtension

# Valeurs autorisées pour les paramètres de type "liste déroulante" (*_NUMBER_FORMAT)
NUMBER_FORMAT_ALPHABETIC = "alphabetique"
NUMBER_FORMAT_NUMERIC = "numerique"
NUMBER_FORMAT_CHOICES = [NUMBER_FORMAT_ALPHABETIC, NUMBER_FORMAT_NUMERIC]
NUMBER_FORMAT_OPTIONS = [
    {"value": NUMBER_FORMAT_NUMERIC, "label": N_("Numérique")},
    {"value": NUMBER_FORMAT_ALPHABETIC, "label": N_("Alphabétique")},
]

# Rubriques de la page de réglages (voir system_setting.py::declare_setting_section).
SETTINGS_SECTION_SCHOOL_YEAR = declare_setting_section("school_year", N_("Année scolaire"), sequence=10)
SETTINGS_SECTION_DIVISION_PART_NAMING = declare_setting_section("division_part_naming", N_("Nommage des parties de classe"), sequence=30)
SETTINGS_SECTION_GROUP_NAMING = declare_setting_section("group_naming", N_("Nommage des groupes"), sequence=40)
_PART: dict[str, Any] = {"section": SETTINGS_SECTION_DIVISION_PART_NAMING}
_GROUP: dict[str, Any] = {"section": SETTINGS_SECTION_GROUP_NAMING}
DIVISION_PART_NAME_HAS_DIV_CODE = declare_setting("DIVISION_PART_NAME_HAS_DIV_CODE", N_("Avec le code classe"), after=["PUBLIC_DISPLAY_HOURS_BY_SEQUENCE"], value_type="boolean", default="true", **_PART)
DIVISION_PART_NAME_HAS_SUBJECT_CODE = declare_setting("DIVISION_PART_NAME_HAS_SUBJECT_CODE", N_("Avec le code matière"), after="DIVISION_PART_NAME_HAS_DIV_CODE", value_type="boolean", default="true", **_PART)
DIVISION_PART_NAME_SEPARATOR = declare_setting("DIVISION_PART_NAME_SEPARATOR", N_("Séparateur"), after="DIVISION_PART_NAME_HAS_SUBJECT_CODE", default="P", **_PART)
DIVISION_PART_NAME_NUMBER_FORMAT = declare_setting("DIVISION_PART_NAME_NUMBER_FORMAT", N_("Numérotation"), after="DIVISION_PART_NAME_SEPARATOR", value_type="select", options=NUMBER_FORMAT_OPTIONS, default=NUMBER_FORMAT_NUMERIC, **_PART)
GROUP_NAME_HAS_DIV_CODE = declare_setting("GROUP_NAME_HAS_DIV_CODE", N_("Avec la première lettre du code classe"), after="DIVISION_PART_NAME_NUMBER_FORMAT", value_type="boolean", default="true", **_GROUP)
GROUP_NAME_HAS_SUBJECT_CODE = declare_setting("GROUP_NAME_HAS_SUBJECT_CODE", N_("Avec le code matière"), after="GROUP_NAME_HAS_DIV_CODE", value_type="boolean", default="true", **_GROUP)
GROUP_NAME_SEPARATOR = declare_setting("GROUP_NAME_SEPARATOR", N_("Séparateur"), after="GROUP_NAME_HAS_SUBJECT_CODE", default="G", **_GROUP)
GROUP_NAME_NUMBER_FORMAT = declare_setting("GROUP_NAME_NUMBER_FORMAT", N_("Numérotation"), after="GROUP_NAME_SEPARATOR", value_type="select", options=NUMBER_FORMAT_OPTIONS, default=NUMBER_FORMAT_NUMERIC, **_GROUP)
SCHOOL_YEAR = declare_setting("SCHOOL_YEAR", N_("Millésime de septembre"), required=True, after="GROUP_NAME_NUMBER_FORMAT",
                              section=SETTINGS_SECTION_SCHOOL_YEAR, value_type="number", min=2000, max=2100,
                              help=N_("Année civile de la rentrée : 2026 pour l'année 2026-2027."))


# Valeurs d'une base neuve, dans l'ordre d'insertion d'avant les modules (voir hooks.py).
NAMING_DEFAULTS = [
    (DIVISION_PART_NAME_HAS_DIV_CODE, "true"),
    (DIVISION_PART_NAME_HAS_SUBJECT_CODE, "true"),
    (DIVISION_PART_NAME_SEPARATOR, "P"),
    (DIVISION_PART_NAME_NUMBER_FORMAT, "numerique"),
    (GROUP_NAME_HAS_DIV_CODE, "true"),
    (GROUP_NAME_HAS_SUBJECT_CODE, "true"),
    (GROUP_NAME_SEPARATOR, "G"),
    (GROUP_NAME_NUMBER_FORMAT, "numerique"),
]


class SystemSettingSchool(_SystemSettingExtension):
    __extends__ = SystemSetting

    @classmethod
    def get_school_year(cls, db) -> int:
        """
        Millésime de l'année scolaire de la base, sur 4 chiffres (2026 = année 2026-2027).
        Seule source de vérité de l'année : une base Skolastix vaut pour une année et une
        seule. Confrontée à ANNEE_SCOLAIRE/@ANNEE à chaque import de flux STS (voir
        base_school_french, wizards/sts_import.py).
        """
        value = cls.get_system_setting_value(db, SCHOOL_YEAR)
        if not value or not str(value).isdigit():
            raise ValueError(_("Le paramètre système SCHOOL_YEAR est manquant ou invalide."))
        return int(value)

    def delete(self, db, **kwargs):
        # Paramètre sans lequel l'application ne sait plus fonctionner : suppression interdite.
        if self.key == SCHOOL_YEAR:
            raise ValueError(_("Il est impossible de supprimer le paramètre système '{key}'.", key=self.key))
        return super().delete(db, **kwargs)

    @classmethod
    def _validate_value_for_key(cls, db, key, value, **kwargs):
        super()._validate_value_for_key(db, key, value, **kwargs)
        key = key.value if hasattr(key, "value") else key
        if key == SCHOOL_YEAR:
            # Millésime de septembre, sur 4 chiffres : l'année scolaire 2026-2027 vaut "2026".
            # Même convention que ANNEE_SCOLAIRE/@ANNEE du fichier STS, avec lequel l'année est
            # confrontée à chaque import.
            if not str(value).isdigit() or len(str(value)) != 4:
                raise ValueError(_("L'année scolaire doit être un millésime à 4 chiffres (ex: 2026 pour l'année scolaire 2026-2027)."))
