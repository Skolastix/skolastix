"""
Colonnes des listes éditables intégrées aux fiches (widget « many2many_ordered_list », décrit dans
l'`info` d'une relation) : la modalité d'élection y reprend sa place, juste après la discipline,
dans les matières d'une MEF et dans les choix de spécialité d'un élève.
"""
from backend.app.modules.base_school.models.mef import Mef
from backend.app.modules.base_school.models.student import Student
from backend.app.core.i18n import N_

ELECTION_METHOD_COLUMN = {"key": "election_method_id", "label": N_("Modalité d'élection"), "resource": "ref_election_methods", "editable": True}


def _insert_column(model, relationship_name: str, after_key: str, column: dict) -> None:
    # Lecture directe de la propriété, sans configurer les mappers (d'autres modules n'ont peut-être
    # pas encore été chargés).
    columns = model.__mapper__._props[relationship_name].info["widgetParams"]["columns"]
    keys = [c["key"] for c in columns]
    if column["key"] in keys:
        return
    columns.insert(keys.index(after_key) + 1, dict(column))


_insert_column(Mef, "mef_services", "discipline_id", ELECTION_METHOD_COLUMN)
_insert_column(Student, "specialty_choices", "subject_id", ELECTION_METHOD_COLUMN)
