"""
Duplication d'enregistrements (architecture.md § 15.AM, spec FR-023) : `CRUDMixin.copy_data()` /
`copy()`, la route `POST /api/generic/{ressource}/copy` et les déclarations des modèles livrés.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.api.generic import MODEL_MAP, make_pydantic_model
from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import EXTERNAL_ID_COLUMN, Base, TransientModel
from backend.app.main import app
from backend.app.modules.base_school.models.period import Period
from backend.app.modules.base_school.models.period_type import PeriodType
from backend.app.modules.base_school.models.school import School
from backend.app.modules.timetable_base.models.alternation import Alternation
from backend.app.modules.timetable_base.models.material import Material
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@pytest.fixture(scope="function", autouse=True)
def setup_dependency_overrides():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(current_db_user, None)


client = TestClient(app)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _add(db: Session, *records):
    for record in records:
        record._via_crud_mixin_create = True
    db.add_all(records)
    db.commit()
    return records


# --- Déclarations des modèles livrés --------------------------------------------------------------

def _copyable_models():
    for resource, model in sorted(MODEL_MAP.items()):
        if issubclass(model, TransientModel) or not hasattr(model, "__table__"):
            continue
        if getattr(model, "__copyable__", True):
            yield resource, model


def _unique_column_sets(table):
    sets = [(column,) for column in table.columns if column.unique]
    sets += [tuple(c.columns) for c in table.constraints if isinstance(c, UniqueConstraint)]
    sets += [tuple(index.columns) for index in table.indexes if index.unique]
    return {tuple(sorted(c.name for c in columns)): columns for columns in sets}


def test_unique_columns_declare_copy():
    """
    Toute contrainte d'unicité d'un modèle duplicable doit avoir une colonne qui déclare ce que
    devient sa valeur à la copie (`copy: False` ou une fonction comme `mark_as_copy`) : recopiée
    telle quelle, elle ferait échouer toute duplication. À défaut, le modèle pose
    `__copyable__ = False`.
    """
    missing = []
    for resource, model in _copyable_models():
        for names, columns in _unique_column_sets(model.__table__).items():
            if names == (EXTERNAL_ID_COLUMN,):
                continue
            if not any("copy" in (column.info or {}) and column.info["copy"] is not True for column in columns):
                missing.append(f"{resource}: {', '.join(names)}")
    assert not missing, "Unicité sans décision de copie :\n" + "\n".join(missing)


def test_columns_not_copied_can_stay_empty():
    """Une colonne `copy: False` doit pouvoir rester vide (nullable ou valeur par défaut)."""
    impossible = []
    for resource, model in _copyable_models():
        for column in model.__table__.columns:
            if (column.info or {}).get("copy") is False and not column.nullable \
                    and column.default is None and column.server_default is None:
                impossible.append(f"{resource}.{column.name}")
    assert not impossible, impossible


def test_copyable_flag_in_schema():
    assert make_pydantic_model(MODEL_MAP["timeslots"]).model_json_schema().get("copyable") is False
    assert "copyable" not in make_pydantic_model(MODEL_MAP["materials"]).model_json_schema()
    # `copy` ne fuit jamais dans le schéma (une fonction ne se sérialise pas).
    code = make_pydantic_model(MODEL_MAP["materials"]).model_json_schema()["properties"]["code"]
    assert "copy" not in code


# --- Route POST /copy -----------------------------------------------------------------------------

def test_copy_suffixes_unique_code_and_keeps_other_values(db_session: Session):
    (material,) = _add(db_session, Material(code="KIT", name="Kit", quantity=4))
    first = client.post("/api/generic/materials/copy", json={"ids": [material.id]})
    assert first.status_code == 200, first.text
    (copy_1,) = first.json()["items"]
    assert copy_1["id"] != material.id
    assert (copy_1["code"], copy_1["name"], copy_1["quantity"]) == ("KIT (copie)", "Kit", 4)
    assert copy_1["external_id"] != material.external_id

    second = client.post("/api/generic/materials/copy", json={"ids": [material.id]})
    assert second.json()["items"][0]["code"] == "KIT (copie 2)"


def test_copy_truncates_to_column_length(db_session: Session):
    (material,) = _add(db_session, Material(code="ABCDEFGHIJKLMNOPQRST", name="Long", quantity=1))
    response = client.post("/api/generic/materials/copy", json={"ids": [material.id]})
    code = response.json()["items"][0]["code"]
    assert code == "ABCDEFGHIJKL (copie)" and len(code) == 20


def test_copy_several_records_at_once(db_session: Session):
    records = _add(db_session, Material(code="A", name="A", quantity=1), Material(code="B", name="B", quantity=1))
    response = client.post("/api/generic/materials/copy", json={"ids": [r.id for r in records]})
    assert sorted(item["code"] for item in response.json()["items"]) == ["A (copie)", "B (copie)"]
    assert client.get("/api/generic/materials").json()["total"] == 4


def test_copy_all_or_nothing(db_session: Session):
    (material,) = _add(db_session, Material(code="A", name="A", quantity=1))
    response = client.post("/api/generic/materials/copy", json={"ids": [material.id, 999999]})
    assert response.status_code == 403
    assert client.get("/api/generic/materials").json()["total"] == 1


def test_copy_default_values(db_session: Session):
    (material,) = _add(db_session, Material(code="A", name="A", quantity=1))
    response = client.post("/api/generic/materials/copy", json={"ids": [material.id], "default": {"code": "Z", "quantity": 9}})
    assert (response.json()["items"][0]["code"], response.json()["items"][0]["quantity"]) == ("Z", 9)


def test_copy_refused_for_non_copyable_model(db_session: Session):
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    (slot,) = _add(db_session, Timeslot(day_of_week=1, minutes_from_midnight=480))
    response = client.post("/api/generic/timeslots/copy", json={"ids": [slot.id]})
    assert response.status_code == 405


# --- Relations ------------------------------------------------------------------------------------

def test_copy_recreates_owned_lines_declared_copy(db_session: Session):
    """PeriodType.periods (one2many déclaré `copy: True`) : les périodes sont recréées pour la copie."""
    school, period_type = _add(db_session, School(name="Lycée"), PeriodType(name="Trimestres"))
    _add(db_session, Period(period_type_id=period_type.id, school_id=school.id, code="T1", name="Trimestre 1",
                            start_date=date(2026, 9, 1), end_date=date(2026, 11, 30)))
    response = client.post("/api/generic/period_types/copy", json={"ids": [period_type.id]})
    assert response.status_code == 200, response.text
    copy = response.json()["items"][0]
    assert copy["name"] == "Trimestres (copie)"
    periods = client.get("/api/generic/periods").json()["items"]
    copied = [p for p in periods if p["period_type_id"] == copy["id"]]
    # Code limité à 10 caractères : suffixe compact. La relation many2one (école) est gardée.
    assert [(p["code"], p["name"], p["school_id"]) for p in copied] == [("T1-2", "Trimestre 1", school.id)]
    # L'original garde sa période.
    assert len([p for p in periods if p["period_type_id"] == period_type.id]) == 1


def test_copy_keeps_many2many_links(db_session: Session):
    school, period_type = _add(db_session, School(name="Lycée"), PeriodType(name="Semestres"))
    (period,) = _add(db_session, Period(period_type_id=period_type.id, school_id=school.id, code="S1", name="S1",
                                        start_date=date(2026, 9, 1), end_date=date(2027, 1, 31)))
    (alternation,) = _add(db_session, Alternation(code="ALT", name="Alternance", week_type="A"))
    alternation.periods = [period]
    db_session.commit()
    response = client.post("/api/generic/alternations/copy", json={"ids": [alternation.id]})
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["period_ids"] == [period.id]


def test_copy_data_skips_owned_lines_by_default(db_session: Session):
    """Un one2many sans `copy: True` n'est pas recopié (Material.courses est un many2many déclaré
    `copy: False` ; Alternation.courses, one2many, n'est pas déclaré)."""
    (alternation,) = _add(db_session, Alternation(code="ALT", name="Alternance", week_type="A"))
    vals = alternation.copy_data(db_session)
    assert "course_ids" not in vals and "courses_ids" not in vals
    assert vals["code"] == "ALT-2"  # colonne de 10 caractères : suffixe compact
    (material,) = _add(db_session, Material(code="M", name="M", quantity=1))
    assert "courses_ids" not in material.copy_data(db_session)


@pytest.mark.requires_modules("base_school_french")
def test_copy_composed_course_is_never_placed_and_keeps_its_rooms(db_session: Session):
    """
    Cours composé placé et épinglé : la copie n'est jamais placée (règle d'intégrité : elle ne peut
    créer aucun chevauchement), ses sous-cours sont recréés, et les salles du parent sont exactement
    celles de l'original — les salles précises héritées des sous-cours ne sont ni doublées ni
    perdues (voir Course.copy).
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    school, _setting, discipline = _add(db_session, School(uai="1234567A", name="Lycée"),
                                        SystemSetting(key="STANDARD_TIMESLOT_DURATION", value="30"),
                                        Discipline(code="GEN", name="Général"))
    (subject,) = _add(db_session, Subject(code="MATH", code_nomenclature="N_MATH", short_name="Maths",
                                          name="Mathématiques", discipline_id=discipline.id))
    room_1, room_2, teacher_1, teacher_2, slot = _add(
        db_session,
        Classroom(code="R1", name="R1", capacity=30, school_id=school.id),
        Classroom(code="R2", name="R2", capacity=30, school_id=school.id),
        Teacher(code="T1", last_name="Un", school_id=school.id),
        Teacher(code="T2", last_name="Deux", school_id=school.id),
        Timeslot(day_of_week=1, minutes_from_midnight=480),
    )

    def requirement(room):
        line = CourseClassroomRequirement(classroom_id=room.id, quantity=1)
        line._via_crud_mixin_create = True
        return line

    children = [
        Course(subject_id=subject.id, school_id=school.id, duration_minutes=30, timeslot_id=slot.id,
               teachers=[teacher], classroom_requirements=[requirement(room)])
        for teacher, room in ((teacher_1, room_1), (teacher_2, room_2))
    ]
    for child in children:
        child._via_crud_mixin_create = True
    (parent,) = _add(db_session, Course(
        subject_id=subject.id, school_id=school.id, duration_minutes=30, timeslot_id=slot.id, is_pinned=True,
        is_composed=True, teachers=[teacher_1, teacher_2], children=children,
        classroom_requirements=[requirement(room_1), requirement(room_2)],
    ))

    copy = parent.copy(db_session)
    db_session.commit()
    db_session.expire_all()

    assert copy.id != parent.id
    assert (copy.timeslot_id, copy.is_pinned) == (None, False)
    assert len(copy.children) == 2 and all(child.timeslot_id is None for child in copy.children)
    assert sorted((l.classroom_id, l.quantity) for l in copy.classroom_requirements) == [(room_1.id, 1), (room_2.id, 1)]
    assert sorted(t.id for t in copy.teachers) == sorted([teacher_1.id, teacher_2.id])
    assert sorted(l.classroom_id for child in copy.children for l in child.classroom_requirements) == sorted([room_1.id, room_2.id])
    # L'original est intact.
    db_session.refresh(parent)
    assert (parent.timeslot_id, parent.is_pinned, len(parent.children)) == (slot.id, True, 2)
