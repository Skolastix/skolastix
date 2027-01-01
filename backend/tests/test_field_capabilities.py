"""
Capacités d'un champ dans une liste — triable, filtrable, regroupable —, publiées pour chaque champ
du schéma comme `fields_get` d'Odoo (`sortable`, `searchable`, `groupable`), déduites de sa nature
et surchargeables par `info={}`. L'interface les lit telles quelles (GenericList.vue). Voir
generic.py::_publish_capabilities et architecture.md § 15.X.
"""
from backend.app.core.api.generic import make_pydantic_model
from backend.app.core.models.custom_filter import CustomFilter
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.service import Service
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.timetable_base.models.course import Course


def _capabilities(model, key: str) -> tuple:
    prop = make_pydantic_model(model, include_id=True).model_json_schema()["properties"][key]
    return prop.get("sortable"), prop.get("filterable"), prop.get("groupable")


def test_plain_columns_can_do_everything():
    assert _capabilities(Discipline, "code") == (True, True, True)
    # Une clé étrangère (many2one) aussi.
    assert _capabilities(Service, "subject_id") == (True, True, True)


def test_audit_fields_are_fields_like_the_others():
    assert _capabilities(Discipline, "create_date") == (True, True, True)
    assert _capabilities(Discipline, "create_user_id") == (True, True, True)


def test_one2many_has_no_capability():
    assert _capabilities(Discipline, "subject_ids") == (False, False, False)


def test_many2many_is_filterable_and_groupable_but_not_sortable():
    assert _capabilities(Service, "teacher_ids") == (False, True, True)


def test_json_and_file_fields_have_no_capability():
    assert _capabilities(Student, "photo") == (False, False, False)


def test_long_text_is_not_groupable():
    assert _capabilities(CustomFilter, "domain") == (True, True, False)
    assert _capabilities(Course, "memo")[2] is False


def test_declared_info_wins(monkeypatch):
    column = Discipline.__table__.c.code
    monkeypatch.setitem(column.info, "sortable", False)
    monkeypatch.setitem(column.info, "groupable", False)
    assert _capabilities(Discipline, "code") == (False, True, False)


def test_capabilities_are_published_in_the_create_schema_too():
    # Les listes intégrées et les fenêtres de liste lisent le schéma de création.
    props = make_pydantic_model(Service).model_json_schema()["properties"]
    assert (props["teacher_ids"]["sortable"], props["teacher_ids"]["groupable"]) == (False, True)
