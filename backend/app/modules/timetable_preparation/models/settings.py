"""Mutualisation de l'effectif réduit : paramètre système du module timetable_preparation."""
from backend.app.core.models.system_setting import declare_setting, declare_setting_section
from backend.app.core.i18n import N_

MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT = declare_setting(
    "MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT",
    N_("Mutualiser les groupes à effectif réduit même sans alignement formel"),
    after=["GROUP_NAME_NUMBER_FORMAT"],
    value_type="boolean",
    section=declare_setting_section("preparation", N_("Pré-rentrée"), sequence=60),
)
