"""
Texte long (colonne `Text`, comme le champ `Text` d'Odoo face au `Char`) : le schéma publié le
marque `multiline`, pour une saisie sur plusieurs lignes en fiche (GenericForm.vue) comme en
cellule de liste (InlineTextArea.vue). Voir generic.py::make_pydantic_model.
"""
from backend.app.core.api.generic import make_pydantic_model
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment


def _prop(model, key: str) -> dict:
    return make_pydantic_model(model, include_id=True).model_json_schema()["properties"][key]


def test_long_text_columns_are_published_multiline():
    assert _prop(StudentCourseAdjustment, "comment")["multiline"] is True
    assert _prop(Course, "memo")["multiline"] is True


def test_short_text_columns_stay_single_line():
    assert "multiline" not in _prop(Course, "name")


def test_declared_info_wins_over_the_column_type(monkeypatch):
    # info={"multiline": False} dispense un texte long ; le schéma publie alors la valeur déclarée.
    column = Course.__table__.c.memo
    monkeypatch.setitem(column.info, "multiline", False)
    assert _prop(Course, "memo")["multiline"] is False
