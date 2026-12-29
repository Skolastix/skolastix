"""
Colonnes de la liste intégrée des matières d'une MEF (widget « one2many », décrit dans
l'`info` de `Mef.mef_services`) : pondération, durées et effectif réduit reprennent leur place après
l'effectif.
"""
from backend.app.modules.base_school.models.mef import Mef
from backend.app.core.i18n import N_

COLUMNS = [
    {"key": "weighting_coefficient_id", "label": N_("Pondération"), "resource": "ref_weighting_coefficients"},
    {"key": "weekly_duration_full_class_minutes", "label": N_("Durée classe entière")},
    {"key": "weekly_duration_reduced_minutes", "label": N_("Durée effectif réduit")},
    {"key": "weekly_duration_split_minutes", "label": N_("Durée effectif dédoublé")},
    {"key": "reduced_group_student_count", "label": N_("Élèves effectif réduit")},
    {"key": "total_weekly_duration_minutes", "label": N_("Durée totale")},
]

_columns = Mef.__mapper__._props["mef_services"].info["widgetParams"]["columns"]
_keys = [column["key"] for column in _columns]
if COLUMNS[0]["key"] not in _keys:
    _position = _keys.index("student_count") + 1
    _columns[_position:_position] = [dict(column) for column in COLUMNS]
