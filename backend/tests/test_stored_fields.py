"""
Champs calculés stockés, le `store=True` d'Odoo (core/models/stored.py ; architecture.md § 5.I) —
décision du 2026-12-30 (suivi de l'audit d'architecture, décision n° 5) : le calcul reste écrit une
seule fois, en Python ; sa valeur est une colonne tenue à jour par l'ORM, donc triable, filtrable,
regroupable et agrégeable au serveur.

- Déclaration : colonne du type de l'annotation, valeur par défaut en base, jamais une entrée de
  l'API ni de l'import ; déclarations fautives refusées.
- Recalcul sur CHAQUE dépendance déclarée (création, modification, suppression, ancien et nouveau
  lien, many2many, chemins pointés, réglages de la grille), dans la même transaction.
- Recalcul en lot : le nombre de requêtes ne grandit pas avec le nombre de lignes touchées.
- Droits : la valeur est calculée sans les règles de lecture de l'utilisateur qui écrit.
- Recalcul complet après des écritures en SQL brut (`recompute_stored_fields`).
- API : filtre, tri, regroupement et somme au serveur ; une valeur envoyée est ignorée.
"""
from datetime import date
from typing import Optional

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base, exposed
from backend.app.core.models.stored import (
    _parse_path,
    check_declarations,
    declare_stored_field,
    fresh_value,
    is_stored,
    recompute_stored_fields,
    stored_fields,
)
from backend.app.main import app
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher, TeacherDiscipline
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base", "timetable_preparation")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        table = Base.metadata.tables["grid_day_settings"]
        for day in range(1, 8):
            opening = {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 1080} if day <= 5 else {}
            session.execute(table.insert().values(day_of_week=day, **opening))
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _school(db):
    return School.create(db, {"uai": "1234567A", "name": "Collège Test"})


def _classes(db):
    """Un établissement, deux MEF, deux classes ; la 6A a les deux MEF, la 6B le premier."""
    school = _school(db)
    grade = RefGrade.create(db, {"name": "6EME"})
    mef1 = Mef.create(db, {"school_id": school.id, "code_national": "10010012110", "name": "6EME", "ref_grade_id": grade.id})
    mef2 = Mef.create(db, {"school_id": school.id, "code_national": "10010012111", "name": "6EME BIL", "ref_grade_id": grade.id})
    a = Division.create(db, {"school_id": school.id, "code": "6A", "name": "6ème A"})
    b = Division.create(db, {"school_id": school.id, "code": "6B", "name": "6ème B"})
    links = {
        ("a", 1): MefDivision.create(db, {"mef_id": mef1.id, "division_id": a.id, "forecast_student_count": 20}),
        ("a", 2): MefDivision.create(db, {"mef_id": mef2.id, "division_id": a.id, "forecast_student_count": 5}),
        ("b", 1): MefDivision.create(db, {"mef_id": mef1.id, "division_id": b.id, "forecast_student_count": 24}),
    }
    return school, mef1, mef2, a, b, links


def _student(db, mef, division, name="Eleve"):
    return Student.create(db, {"first_name": name, "last_name": name, "mef_id": mef.id, "division_id": division.id if division else None})


def _stored_in_table(db, model, record_id, name):
    """Valeur écrite dans la table (et non celle de l'objet en mémoire)."""
    table = model.__table__
    return db.execute(select(table.c[name]).where(table.c.id == record_id)).scalar_one()


# --- Déclaration ----------------------------------------------------------------------------------

def test_a_stored_field_is_a_typed_column_with_a_database_default():
    column = Division.__table__.c.total_computed_student_count
    assert str(column.type) == "INTEGER" and not column.nullable and column.server_default.arg == "0"
    assert "total_computed_student_count" not in Division._extra_fields
    from backend.app.modules.timetable_base.models.half_board import HalfBoardService
    assert str(HalfBoardService.__table__.c.is_conform.type) == "BOOLEAN"
    assert is_stored(Teacher, "hsa_duration_minutes") and list(stored_fields(Teacher))[-1] == "hsa_duration_minutes"


def test_a_stored_field_is_never_an_input():
    from backend.app.core.api.generic import make_pydantic_model
    from backend.app.core.data_exchange.fields import model_fields

    for schema in (make_pydantic_model(Division), make_pydantic_model(Division, all_optional=True)):
        assert "total_computed_student_count" not in schema.model_fields
    read = make_pydantic_model(Division, include_id=True).model_fields["total_computed_student_count"]
    assert read.json_schema_extra["readOnly"] is True and read.json_schema_extra["filterable"] is True
    by_name = {f.name: f for f in model_fields(Division)}
    assert by_name["total_computed_student_count"].importable is False


def test_every_declared_dependency_resolves():
    check_declarations()


def test_bad_declarations_are_refused():
    with pytest.raises(TypeError, match="depends"):
        exposed(store=True)
    with pytest.raises(TypeError, match="ne désigne pas"):
        _parse_path(Division, "mef_links.display_name")
    with pytest.raises(TypeError, match="ne désigne pas"):
        _parse_path(Division, "code.name")

    class NotMapped:
        @exposed(store=True, depends=("code",))
        @property
        def label(self) -> str:
            return ""

    with pytest.raises(TypeError, match="-> int"):
        declare_stored_field(NotMapped, "label", NotMapped.__dict__["label"])


# --- Recalcul sur chaque dépendance -------------------------------------------------------------

def test_class_counts_follow_links_and_students(db):
    _school_, mef1, mef2, a, b, links = _classes(db)
    db.commit()
    assert (a.total_forecast_student_count, b.total_forecast_student_count) == (25, 24)
    links[("a", 2)].update(db, {"forecast_student_count": 7})
    assert a.total_forecast_student_count == 27

    s1 = _student(db, mef1, a, "Un")
    s2 = _student(db, mef2, a, "Deux")
    assert a.total_computed_student_count == 2 and b.total_computed_student_count == 0
    assert (links[("a", 1)].computed_student_count, links[("a", 2)].computed_student_count) == (1, 1)

    # Changement de classe : l'ancienne ET la nouvelle classe sont recalculées.
    s1.update(db, {"division_id": b.id})
    assert (a.total_computed_student_count, b.total_computed_student_count) == (1, 1)
    assert (links[("a", 1)].computed_student_count, links[("b", 1)].computed_student_count) == (0, 1)
    # Changement de MEF dans la même classe : le lien MEF–classe suit.
    s2.update(db, {"mef_id": mef1.id})
    assert (links[("a", 1)].computed_student_count, links[("a", 2)].computed_student_count) == (1, 0)
    # Élève sorti de toute classe, puis supprimé.
    s2.update(db, {"division_id": None})
    assert a.total_computed_student_count == 0
    s1.delete(db)
    db.flush()
    assert b.total_computed_student_count == 0
    # Lien supprimé : la prévision de la classe suit.
    links[("a", 2)].delete(db)
    db.flush()
    assert a.total_forecast_student_count == 20
    # Écrit en base dans la même transaction, avant toute validation.
    assert _stored_in_table(db, Division, a.id, "total_forecast_student_count") == 20
    db.rollback()
    assert _stored_in_table(db, Division, a.id, "total_forecast_student_count") == 25  # rien de validé


def test_a_new_record_is_computed_at_creation(db):
    _school_, mef1, _mef2, a, _b, _links = _classes(db)
    _student(db, mef1, a)
    db.commit()
    assert _stored_in_table(db, Division, a.id, "total_computed_student_count") == 1
    assert _stored_in_table(db, Division, a.id, "total_forecast_student_count") == 25


def _course_setup(db):
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.modality import Modality
    from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient

    # Lignes de référence par défaut des cours (modalité 1, pondération 1), comme dans une vraie base :
    # PostgreSQL applique les clés étrangères.
    Modality.create(db, {"code": "CG", "name": "COURS", "long_name": "COURS GENERAL"})
    RefWeightingCoefficient.create(db, {"weighting_coefficient": 1.0})
    school = _school(db)
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subject = Subject.create(db, {"code": "MATH", "code_nomenclature": "N_MATH", "short_name": "Ma", "name": "Maths", "discipline_id": discipline.id})
    group = Classroom.create(db, {"code": "G", "name": "Groupe", "school_id": school.id})
    Classroom.create(db, {"code": "A", "name": "Salle A", "school_id": school.id, "parent_classroom_id": group.id})
    single = Classroom.create(db, {"code": "S", "name": "Salle seule", "school_id": school.id})
    course = Course.create(db, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60})
    return school, discipline, subject, group, single, course


def test_rooms_to_assign_follow_requirements_and_room_groups(db):
    from backend.app.modules.timetable_base.models.classroom import Classroom
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement

    school, _d, _s, group, single, course = _course_setup(db)
    assert course.unassigned_classroom_count == 0
    requirement = CourseClassroomRequirement.create(db, {"course_id": course.id, "classroom_id": group.id, "quantity": 2})
    assert course.unassigned_classroom_count == 2
    requirement.update(db, {"quantity": 1})
    assert course.unassigned_classroom_count == 1
    # Attribution d'une salle précise (une nouvelle ligne, comme l'attribution automatique) et
    # retrait de la demande sur le groupe.
    precise = CourseClassroomRequirement.create(db, {"course_id": course.id, "classroom_id": single.id, "quantity": 1})
    requirement.delete(db)
    db.flush()
    assert course.unassigned_classroom_count == 0
    # La salle demandée devient un groupe (une salle y est rangée) : trois maillons plus loin.
    room = Classroom.create(db, {"code": "S1", "name": "Sous-salle", "school_id": school.id, "parent_classroom_id": single.id})
    assert course.unassigned_classroom_count == 1
    room.delete(db)
    db.flush()
    assert course.unassigned_classroom_count == 0
    assert precise.quantity == 1


def test_teacher_hours_follow_lines_courses_and_their_periods(db):
    from backend.app.modules.base_school.models.period import Period
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_preparation.models.ref_are import RefAre
    from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient
    from backend.app.modules.timetable_preparation.models.teacher import TeacherAre

    school, discipline, subject, _g, _s, course = _course_setup(db)
    teacher = Teacher.create(db, {"code": "T1", "last_name": "Prof", "school_id": school.id})
    TeacherDiscipline.create(db, {"teacher_id": teacher.id, "discipline_id": discipline.id, "duration_minutes": 120})
    assert (teacher.discipline_duration_minutes, teacher.hsa_duration_minutes) == (120, -120)

    course.update(db, {"teacher_ids": [teacher.id]})  # many2many, côté cours
    assert (teacher.taught_raw_duration_minutes, teacher.hsa_duration_minutes) == (60, -60)
    course.update(db, {"duration_minutes": 90})
    assert teacher.taught_raw_duration_minutes == 90
    course.update(db, {"week_type": "A"})
    assert teacher.taught_raw_duration_minutes == 45

    coefficient = RefWeightingCoefficient.create(db, {"weighting_coefficient": 2.0})
    course.update(db, {"weighting_coefficient_id": coefficient.id})
    assert teacher.taught_weighted_duration_minutes == 90
    coefficient.update(db, {"weighting_coefficient": 1.5})  # deux maillons plus loin
    assert teacher.taught_weighted_duration_minutes == 68

    ref_are = RefAre.create(db, {"code": "ARE1", "name": "ARE"})
    TeacherAre.create(db, {"teacher_id": teacher.id, "ref_are_id": ref_are.id, "duration_minutes": 60})
    assert (teacher.are_duration_minutes, teacher.hsa_duration_minutes) == (60, 68 + 60 - 120)

    # Cours d'un trimestre sur deux : la part de l'année suit les dates des périodes.
    period_type = PeriodType.create(db, {"name": "Semestre"})
    s1 = Period.create(db, {"period_type_id": period_type.id, "school_id": school.id, "code": "S1", "name": "S1",
                            "start_date": date(2026, 9, 1), "end_date": date(2026, 12, 31)})
    s2 = Period.create(db, {"period_type_id": period_type.id, "school_id": school.id, "code": "S2", "name": "S2",
                            "start_date": date(2027, 1, 1), "end_date": date(2027, 4, 30)})
    course.update(db, {"period_type_id": period_type.id, "period_ids": [s1.id]})
    assert teacher.taught_raw_duration_minutes == round(90 * 0.5 * (122 / 242))
    s2.update(db, {"end_date": date(2027, 6, 30)})  # une autre période du type : la part de l'année change
    final = round(90 * 0.5 * (122 / 303))
    assert teacher.taught_raw_duration_minutes == final

    # Le cours change d'enseignant, puis disparaît : l'ancien enseignant est recalculé.
    other = Teacher.create(db, {"code": "T2", "last_name": "Autre", "school_id": school.id})
    course.update(db, {"teacher_ids": [other.id]})
    assert (teacher.taught_raw_duration_minutes, other.taught_raw_duration_minutes) == (0, final)
    course.delete(db)
    db.flush()
    assert other.taught_raw_duration_minutes == 0
    assert all(fresh_value(teacher, name) == getattr(teacher, name) for name in stored_fields(Teacher))
    assert db.query(Course).count() == 0


def test_composed_course_counts_only_by_its_children(db):
    from backend.app.modules.timetable_base.models.course import Course

    school, _d, subject, _g, _s, course = _course_setup(db)
    teacher = Teacher.create(db, {"code": "T1", "last_name": "Prof", "school_id": school.id})
    course.update(db, {"teacher_ids": [teacher.id]})
    assert teacher.taught_raw_duration_minutes == 60
    Course.create(db, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 30, "parent_id": course.id})
    assert teacher.taught_raw_duration_minutes == 0  # le parent ne compte plus que par ses enfants


def test_half_board_conformity_follows_the_grid(db):
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
    from backend.app.modules.timetable_base.models.half_board import HalfBoardService

    _school(db)
    service = HalfBoardService.create(db, {"name": "1er", "start_minutes_after_midnight": 690, "duration_minutes": 60, "days_of_week": [1, 4]})
    assert service.is_conform is True
    thursday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 4).one()
    thursday.update(db, {"hour_day_end_minutes_after_midnight": 12 * 60})  # le service déborde le jeudi
    assert service.is_conform is False
    service.update(db, {"days_of_week": [1]})  # plus ouvert le jeudi
    assert service.is_conform is True
    setting = db.query(SystemSetting).filter(SystemSetting.key == "STANDARD_TIMESLOT_DURATION").one()
    setting.update(db, {"value": "60"})  # pas horaire d'une heure : 11h30 n'en est plus un multiple
    assert service.is_conform is False


# --- Lot ------------------------------------------------------------------------------------------

def _count_queries(db, action) -> int:
    counter = {"n": 0}

    def count(*_args, **_kwargs):
        counter["n"] += 1

    event.listen(test_engine, "before_cursor_execute", count)
    try:
        action()
    finally:
        event.remove(test_engine, "before_cursor_execute", count)
    return counter["n"]


def test_recompute_is_batched(db):
    """Une écriture qui touche N classes ne coûte pas N fois plus de requêtes de recalcul."""
    school = _school(db)
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "10010012110", "name": "6EME", "ref_grade_id": grade.id})

    def build(count):
        divisions = [Division.create(db, {"school_id": school.id, "code": f"D{count}-{i}", "name": f"D{i}"}) for i in range(count)]
        for division in divisions:
            MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id})
        students = [Student(first_name="E", last_name=f"{count}-{i}", mef_id=mef.id, division_id=d.id) for i, d in enumerate(divisions)]
        for student in students:
            student._via_crud_mixin_create = True  # un seul vidage pour toutes les lignes
        db.flush()
        return divisions, students

    costs = []
    for count in (2, 8):
        divisions, students = build(count)
        db.add_all(students)
        costs.append(_count_queries(db, db.flush))
        assert all(d.total_computed_student_count == 1 for d in divisions)
    assert costs[1] - costs[0] <= 6, costs  # les INSERT des élèves seuls (6 de plus), aucun recalcul par ligne


# --- Droits ---------------------------------------------------------------------------------------

def test_value_is_computed_without_the_writer_read_rules(db):
    """Un utilisateur qui ne lit que ses propres élèves (domaine) déclenche le recalcul : l'effectif
    stocké compte TOUS les élèves de la classe, comme Odoo calcule un champ stocké en mode système."""
    _school_, mef1, _mef2, a, _b, _links = _classes(db)
    _student(db, mef1, a, "Visible")
    _student(db, mef1, a, "Cache")
    user = User.create(db, {"first_name": "R", "last_name": "Restreint", "email": None})
    group = ResGroup.create(db, {"name": "Restreint"})
    group.update(db, {"user_ids": [user.id]})
    for model in ("divisions", "mef_divisions", "mefs", "schools", "ref_grades"):
        IrModelAccess.create(db, {"model": model, "group_id": group.id, "perm_read": True, "perm_write": True, "perm_create": True})
    IrModelAccess.create(db, {"model": "students", "group_id": group.id, "perm_read": True, "perm_write": True,
                              "perm_create": True, "domain": '[["last_name", "=", "Visible"]]'})
    db.commit()
    db.skolastix_user_id = user.id
    try:
        assert db.query(Student).count() == 1  # il ne lit qu'un élève
        visible = db.query(Student).one()
        visible.update(db, {"first_name": "Renommé"})
        _student(db, mef1, a, "Visible")  # une création qui déclenche le recalcul de la classe
        assert a.total_computed_student_count == 3
    finally:
        db.skolastix_user_id = None
    db.commit()
    assert _stored_in_table(db, Division, a.id, "total_computed_student_count") == 3


# --- Recalcul complet -----------------------------------------------------------------------------

def test_full_recompute_repairs_raw_sql_writes(db):
    _school_, mef1, _mef2, a, b, _links = _classes(db)
    db.commit()
    db.execute(text("INSERT INTO students (first_name, last_name, mef_id, division_id) VALUES ('B', 'Brut', :m, :d)"),
               {"m": mef1.id, "d": b.id})
    db.execute(text("UPDATE divisions SET total_forecast_student_count = 999 WHERE id = :id"), {"id": a.id})
    db.commit()
    assert _stored_in_table(db, Division, b.id, "total_computed_student_count") == 0  # l'ORM n'a rien vu
    written = recompute_stored_fields(db)
    db.commit()
    assert written["divisions"] == 2 and written["mef_divisions"] == 1
    assert _stored_in_table(db, Division, b.id, "total_computed_student_count") == 1
    assert _stored_in_table(db, Division, a.id, "total_forecast_student_count") == 25
    assert recompute_stored_fields(db) == {name: 0 for name in written}  # rien d'autre à corriger


# --- API ------------------------------------------------------------------------------------------

@pytest.fixture
def client(db):
    def override_get_db():
        session = TestSessionLocal()
        try:
            yield session
            session.commit()
        finally:
            session.close()

    def override_current_db_user(session=Depends(get_db)):
        return None

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = override_current_db_user
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_stored_fields_filter_sort_and_group_on_the_server(db, client):
    import json

    _school_, mef1, _mef2, a, b, _links = _classes(db)
    _student(db, mef1, a)
    db.commit()
    rows = client.get("/api/generic/divisions", params={"domain": json.dumps([["total_computed_student_count", "=", 0]]), "fields": "code"}).json()
    assert [row["code"] for row in rows["items"]] == ["6B"]
    rows = client.get("/api/generic/divisions", params={"order": "total_forecast_student_count desc", "fields": "code"}).json()
    assert [row["code"] for row in rows["items"]] == ["6A", "6B"]
    groups = client.get("/api/generic/mef_divisions/read_group", params={"groupby": "mef_id", "fields": "computed_student_count:sum"}).json()
    assert {group["mef_id"][0]: group["computed_student_count:sum"] for group in groups["groups"]} == {mef1.id: 1, _mef2.id: 0}
    # Une valeur envoyée est ignorée : le serveur la recalcule.
    response = client.patch(f"/api/generic/divisions/{b.id}", json={"name": "6ème B bis", "total_computed_student_count": 40})
    assert response.status_code == 200, response.text
    assert response.json()["total_computed_student_count"] == 0


# --- Migrations de remplissage ----------------------------------------------------------------------

def test_module_migrations_fill_the_new_columns(db):
    """Une base mise à niveau reçoit les colonnes à zéro (ajouts automatiques du schéma) ; les
    scripts `post_` des trois modules les remplissent, et un second passage ne réécrit rien."""
    import importlib

    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
    from backend.app.modules.timetable_base.models.half_board import HalfBoardService

    school, discipline, _subject, group, _single, course = _course_setup(db)
    CourseClassroomRequirement.create(db, {"course_id": course.id, "classroom_id": group.id, "quantity": 2})
    teacher = Teacher.create(db, {"code": "T1", "last_name": "Prof", "school_id": school.id})
    TeacherDiscipline.create(db, {"teacher_id": teacher.id, "discipline_id": discipline.id, "duration_minutes": 120})
    course.update(db, {"teacher_ids": [teacher.id]})
    service = HalfBoardService.create(db, {"name": "1er", "start_minutes_after_midnight": 690, "duration_minutes": 60, "days_of_week": [1]})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "10010012110", "name": "6EME", "ref_grade_id": grade.id})
    division = Division.create(db, {"school_id": school.id, "code": "6A", "name": "6ème A"})
    link = MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 20})
    _student(db, mef, division)
    db.commit()
    expected = {
        (Division, division.id, "total_forecast_student_count"): 20,
        (Division, division.id, "total_computed_student_count"): 1,
        (Division, division.id, "ref_grade_id"): grade.id,
        (MefDivision, link.id, "computed_student_count"): 1,
        (Course, course.id, "unassigned_classroom_count"): 2,
        (HalfBoardService, service.id, "is_conform"): True,
        (Teacher, teacher.id, "taught_raw_duration_minutes"): 60,
        (Teacher, teacher.id, "hsa_duration_minutes"): -60,
    }
    from sqlalchemy import update

    for model in (Division, MefDivision, Course, HalfBoardService, Teacher):
        table = model.__table__
        # Valeur par défaut de la colonne ; un lien stocké n'en a pas : vide.
        db.execute(update(table).values({
            name: (table.c[name].default.arg if table.c[name].default is not None else None) for name in stored_fields(model)
        }))
    db.commit()
    db.expire_all()
    assert _stored_in_table(db, Teacher, teacher.id, "hsa_duration_minutes") == 0

    scripts = [
        "backend.app.modules.base_school.migrations.v1_14_0.post_fill_stored_student_counts",
        "backend.app.modules.base_school.migrations.v1_17_0.post_fill_division_grade",
        "backend.app.modules.timetable_base.migrations.v1_13_0.post_fill_stored_course_and_half_board_fields",
        "backend.app.modules.timetable_preparation.migrations.v1_2_0.post_fill_stored_teacher_hours",
    ]
    for script in scripts:
        importlib.import_module(script).migrate(db, "0")
    db.commit()
    for (model, record_id, name), value in expected.items():
        assert _stored_in_table(db, model, record_id, name) == value, (model.__name__, name)
    assert sum(recompute_stored_fields(db).values()) == 0  # un second passage ne réécrit rien


# --- Lien stocké (Many2one calculé stocké, 2026-12-31) ---------------------------------------------

def test_a_stored_link_is_a_nullable_foreign_key():
    column = Division.__table__.c.ref_grade_id
    assert column.nullable and [fk.column.table.name for fk in column.foreign_keys] == ["ref_grades"]

    class NoResource:
        @exposed(store=True, depends=("code",))
        @property
        def link_id(self) -> "Optional[int]":
            return None

    with pytest.raises(TypeError, match="ressource"):
        declare_stored_field(NoResource, "link_id", NoResource.__dict__["link_id"])


def test_class_grade_follows_its_mefs(db):
    school, mef1, mef2, a, b, links = _classes(db)
    db.commit()
    assert a.ref_grade_id == b.ref_grade_id == mef1.ref_grade_id
    # Un MEF d'un autre niveau dans la classe : le niveau devient vide (classe à plusieurs niveaux).
    other = RefGrade.create(db, {"name": "5EME"})
    mef2.update(db, {"ref_grade_id": other.id})
    assert a.ref_grade_id is None and b.ref_grade_id == mef1.ref_grade_id
    assert _stored_in_table(db, Division, a.id, "ref_grade_id") is None
    # Le lien vers ce MEF supprimé : la classe retrouve un niveau.
    links[("a", 2)].delete(db)
    db.flush()
    assert a.ref_grade_id == mef1.ref_grade_id
    # Une classe sans MEF n'a pas de niveau.
    c = Division.create(db, {"school_id": school.id, "code": "6C", "name": "6ème C"})
    assert c.ref_grade_id is None


def test_classes_group_by_grade_on_the_server(db, client):
    _school_, mef1, _mef2, _a, _b, _links = _classes(db)
    db.commit()
    groups = client.get("/api/generic/divisions/read_group", params={"groupby": "ref_grade_id"}).json()
    assert [(group["ref_grade_id"][0], group["ref_grade_id"][1], group["__count"]) for group in groups["groups"]] == [(mef1.ref_grade_id, "6EME", 2)]
