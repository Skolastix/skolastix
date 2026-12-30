"""Paramètres système du module timetable_preparation : mutualisation de l'effectif réduit, effectif
max proposé pour un groupe de spécialité."""
from backend.app.core.models.system_setting import declare_setting, declare_setting_section
from backend.app.core.i18n import N_

MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT = declare_setting(
    "MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT",
    N_("Mutualiser les groupes à effectif réduit même sans alignement formel"),
    after=["GROUP_NAME_NUMBER_FORMAT"],
    value_type="boolean",
    section=declare_setting_section("preparation", N_("Pré-rentrée"), sequence=60),
)

# Effectif max proposé pour une spécialité demandée qui n'a pas encore de seuil (action « Ajouter les
# spécialités demandées » de l'écran « Groupes de spécialité », spec.md).
SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS = declare_setting(
    "SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS",
    N_("Effectif max. d'un groupe de spécialité par défaut"),
    after=["MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT"],
    value_type="number",
    default="35",
    min=1,
    max=50,
    section="preparation",
)
