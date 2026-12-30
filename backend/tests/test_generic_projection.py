"""
Projection `?fields=`, projection nommée de la grille, champs calculés « par lot », recherche par nom
(`name_search`) et mixin `HasResourceConstraint` — audit d'architecture du 2026-12-29, SEP-5 temps 1,
BACK-2, FRONT-1 (côté serveur) et GEN-6 point 3 ; architecture.md § 5.H.

Ce que ces tests tiennent :
- `?fields=` ne renvoie que les champs demandés, plus `id` et `relation_names` (noms des seuls liens
  demandés) ; un champ calculé non demandé n'est pas évalué ; un nom inconnu est une erreur 400 ;
  sans `fields`, la réponse est celle d'avant (même contenu que `fields=` avec tous les champs) ;
- la projection `grid` des cours est valide et ne calcule pas la liste des élèves ;
- un champ « par lot » donne la même valeur pour une page que pour un enregistrement isolé, et sa
  méthode n'est appelée qu'une fois par page ;
- `name_search` cherche mot à mot dans les colonnes de nom, applique `domain`, `limit` et les droits
  de lecture ;
- la ligne de contraintes d'un enseignant est une relation (chargée en lot), créée à la première
  écriture et supprimée avec lui — sans quoi, sous SQLite, l'enseignant créé ensuite avec le même
  identifiant en héritait.
"""
import json
from datetime import date

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.relation_names import RELATION_NAMES_FIELD
from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base
from backend.app.main import app
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import drop_sqlite_unique_constraint, is_postgres_backend, make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base", "timetable_preparation")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

# Utilisateur courant des requêtes HTTP du test (None : mode système).
_ACTING = {"user_id": None}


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


def override_current_db_user(db=Depends(get_db)):
    db.skolastix_user_id = _ACTING["user_id"]
    return db.get(User, _ACTING["user_id"]) if _ACTING["user_id"] is not None else None


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = override_current_db_user
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "60"})
        session.commit()
        yield session
    finally:
        session.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


client = TestClient(app)


def _user_with(db, grants):
    """Utilisateur et son groupe, avec les droits `grants` [(table, perms, domaine)]."""
    user = User.create(db, {"first_name": "Compte", "last_name": "Testé", "email": None})
    group = ResGroup.create(db, {"name": f"Groupe {user.id}"})
    group.update(db, {"user_ids": [user.id]})
    for table, perms, domain in grants:
        IrModelAccess.create(db, {
            "model": table, "group_id": group.id,
            "perm_read": "r" in perms, "perm_write": "w" in perms,
            "perm_create": "c" in perms, "perm_unlink": "u" in perms,
            "domain": json.dumps(domain) if domain is not None else None,
        })
    db.commit()
    return user.id


@pytest.fixture
def school(db):
    """Une classe de 6 élèves (3 par partie de classe), trois enseignants, cinq cours, dont un placé
    où un élève d'une autre classe est détaché, et un cours composé."""
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.group import ClassPart, Partition
    from backend.app.modules.base_school.models.student import StudentClassPartLink
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.modality import Modality
    from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    Modality.create(db, {"code": "CG", "name": "COURS", "long_name": "COURS GENERAL"})
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 60,
    })
    divisions = []
    for code in ("6A", "6B"):
        division = Division.create(db, {"code": code, "name": f"6e {code[1]}", "school_id": school.id})
        MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
        divisions.append(division)
    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": divisions[0].id})
    parts = [ClassPart.create(db, {"partition_id": partition.id, "name": name}) for name in ("Allemand", "Espagnol")]
    discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
    subjects = [
        Subject.create(db, {"code": code, "code_nomenclature": f"NOM_{code}", "short_name": code, "name": name, "discipline_id": discipline.id})
        for code, name in (("MATH", "Mathématiques"), ("ALL", "Allemand"))
    ]
    teachers = [
        Teacher.create(db, {"code": code, "first_name": first, "last_name": last, "school_id": school.id})
        for code, first, last in (("T1", "Jean", "DUPONT"), ("T2", "Léa", "DUPONT"), ("T3", "Ada", "LOVELACE"))
    ]
    students = []
    for index in range(6):
        student = Student.create(db, {"first_name": f"Élève {index}", "last_name": f"NOM{index}",
                                      "mef_id": mef.id, "division_id": divisions[0].id})
        StudentClassPartLink.create(db, {"student_id": student.id, "class_part_id": parts[index % 2].id, "begin_date": date(2026, 9, 1)})
        students.append(student)
    outsider = Student.create(db, {"first_name": "Paul", "last_name": "AILLEURS", "mef_id": mef.id, "division_id": divisions[1].id})
    timeslot = Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 480})
    db.commit()
    common = {"school_id": school.id, "duration_minutes": 60}
    whole = Course.create(db, {**common, "subject_id": subjects[0].id, "teacher_ids": [teachers[0].id],
                               "division_ids": [divisions[0].id], "timeslot_id": timeslot.id})
    german = Course.create(db, {**common, "subject_id": subjects[1].id, "teacher_ids": [teachers[1].id],
                                "class_part_ids": [parts[0].id]})
    Course.create(db, {**common, "subject_id": subjects[1].id, "teacher_ids": [teachers[1].id],
                       "class_part_ids": [parts[1].id], "division_ids": [divisions[1].id]})
    Course.create(db, {**common, "subject_id": subjects[0].id, "teacher_ids": [teachers[2].id],
                       "division_ids": [divisions[1].id]})
    db.commit()
    StudentCourseAdjustment.create(db, {"student_id": outsider.id, "course_id": whole.id, "mode": "DETACHED", "begin_date": date(2026, 9, 1)})
    StudentCourseAdjustment.create(db, {"student_id": students[0].id, "course_id": german.id, "mode": "NOT_FOLLOWED", "begin_date": date(2026, 9, 1)})
    db.commit()
    return {"school": school.id, "teachers": [t.id for t in teachers], "divisions": [d.id for d in divisions],
            "whole": whole.id, "german": german.id}


def _count_queries(call):
    statements = []

    def count(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", count)
    try:
        result = call()
    finally:
        event.remove(test_engine, "before_cursor_execute", count)
    return len(statements), result


# --- ?fields= ------------------------------------------------------------------------------------

class TestFields:
    def test_only_requested_fields_plus_id_and_their_names(self, db, school):
        response = client.get("/api/generic/courses?fields=name,teacher_ids,subject_id")
        assert response.status_code == 200, response.text
        rows = response.json()["items"]
        assert rows
        for row in rows:
            assert set(row) == {"id", "name", "teacher_ids", "subject_id", RELATION_NAMES_FIELD}
            assert set(row[RELATION_NAMES_FIELD]) <= {"teacher_ids", "subject_id"}
        names = rows[0][RELATION_NAMES_FIELD]
        assert "DUPONT" in names["teacher_ids"][0][1]

    def test_without_relation_field_names_are_empty(self, db, school):
        rows = client.get("/api/generic/courses?fields=name").json()["items"]
        assert all(row[RELATION_NAMES_FIELD] == {} for row in rows)

    def test_computed_fields_not_requested_are_not_evaluated(self, db, school, monkeypatch):
        from backend.app.modules.timetable_base.models.course import Course

        def forbidden(cls, *args, **kwargs):
            raise AssertionError("liste des élèves calculée alors qu'elle n'est pas demandée")

        monkeypatch.setattr(Course, "_compute_rosters", classmethod(forbidden))
        monkeypatch.setattr(Course, "_compute_course_constraint_ids", classmethod(forbidden))
        assert client.get("/api/generic/courses?fields=name,timeslot_id").status_code == 200
        assert client.get(f"/api/generic/courses/{school['whole']}?fields=name").status_code == 200
        assert client.get("/api/generic/courses?projection=grid").status_code == 200

    def test_full_projection_equals_the_unprojected_list(self, db, school):
        full = client.get("/api/generic/teachers").json()["items"]
        keys = [key for key in full[0] if key != RELATION_NAMES_FIELD]
        projected = client.get("/api/generic/teachers?fields=" + ",".join(keys)).json()["items"]
        assert projected == full

    def test_read_endpoint_accepts_fields(self, db, school):
        teacher_id = school["teachers"][0]
        row = client.get(f"/api/generic/teachers/{teacher_id}?fields=last_name,max_hours_per_day").json()
        assert set(row) == {"id", "last_name", "max_hours_per_day", RELATION_NAMES_FIELD}
        full = client.get(f"/api/generic/teachers/{teacher_id}").json()
        assert row["last_name"] == full["last_name"] == "DUPONT"

    @pytest.mark.parametrize("query", [
        "fields=name,nope", "fields=name&projection=grid", "projection=nope",
    ])
    def test_invalid_projection_is_refused(self, db, school, query):
        assert client.get(f"/api/generic/courses?{query}").status_code == 400

    def test_grid_projection(self, db, school):
        from backend.app.modules.timetable_base.models.course import Course

        rows = client.get("/api/generic/courses?projection=grid").json()["items"]
        assert set(rows[0]) == set(Course._projections["grid"]) | {"id", RELATION_NAMES_FIELD}
        assert "student_ids" not in rows[0]

    def test_filters_still_apply_with_fields(self, db, school):
        rows = client.get(f"/api/generic/courses?fields=name&ids={school['whole']}").json()["items"]
        assert [row["id"] for row in rows] == [school["whole"]]


# --- Champs « par lot » ---------------------------------------------------------------------------

class TestBatchFields:
    def test_list_values_equal_single_record_values(self, db, school):
        from backend.app.modules.timetable_base.models.course import Course

        rows = {row["id"]: row for row in client.get("/api/generic/courses").json()["items"]}
        session = TestSessionLocal()
        try:
            for course in session.scalars(select(Course)):
                assert rows[course.id]["student_ids"] == course.student_ids
                assert rows[course.id]["student_previews"] == course.student_previews
                assert rows[course.id]["course_constraint_ids"] == course.course_constraint_ids
            for division in session.scalars(select(Division)):
                expected = sum(link.computed_student_count for link in division.mef_links)
                assert division.total_computed_student_count == expected
        finally:
            session.close()
        whole = rows[school["whole"]]
        mentions = {preview["last_name"]: preview["mention"] for preview in whole["student_previews"]}
        assert mentions["AILLEURS"] == "détaché"
        assert len(whole["student_ids"]) == 7
        # Élève 0 ne suit pas le cours d'allemand de sa partie de classe.
        german = rows[school["german"]]
        assert len(german["student_ids"]) == 2

    def test_batch_method_called_once_per_page(self, db, school, monkeypatch):
        from backend.app.modules.timetable_base.models.course import Course

        calls = []
        original = Course._compute_rosters.__func__

        def counted(cls, db_, records, fields):
            calls.append((len(records), set(fields)))
            return original(cls, db_, records, fields)

        monkeypatch.setattr(Course, "_compute_rosters", classmethod(counted))
        rows = client.get("/api/generic/courses").json()["items"]
        assert calls == [(len(rows), {"student_ids", "student_previews"})]

    def test_division_counts(self, db, school):
        rows = {row["id"]: row for row in client.get("/api/generic/divisions").json()["items"]}
        assert rows[school["divisions"][0]]["total_computed_student_count"] == 6
        assert rows[school["divisions"][1]]["total_computed_student_count"] == 1
        links = client.get("/api/generic/mef_divisions").json()["items"]
        assert sorted(link["computed_student_count"] for link in links) == [1, 6]


# --- name_search ----------------------------------------------------------------------------------

class TestNameSearch:
    def test_words_match_name_columns(self, db, school):
        result = client.get("/api/generic/teachers/name_search?q=dupont").json()
        assert sorted(row[0] for row in result) == school["teachers"][:2]
        result = client.get("/api/generic/teachers/name_search", params={"q": "dupont léa"}).json()
        assert len(result) == 1 and result[0][0] == school["teachers"][1]
        assert isinstance(result[0][1], str) and "DUPONT" in result[0][1]

    def test_empty_query_limit_and_domain(self, db, school):
        assert len(client.get("/api/generic/teachers/name_search?limit=2").json()) == 2
        domain = json.dumps([["id", "in", school["teachers"][1:]]])
        result = client.get("/api/generic/teachers/name_search", params={"q": "dupont", "domain": domain}).json()
        assert [row[0] for row in result] == [school["teachers"][1]]
        assert client.get("/api/generic/teachers/name_search", params={"domain": "{"}).status_code == 400

    def test_model_without_name_column_filters_on_display_name(self, db, school):
        result = client.get("/api/generic/mef_divisions/name_search?q=6e B").json()
        assert len(result) == 1 and "6e B" in result[0][1]

    def test_read_rights_apply(self, db, school):
        _ACTING["user_id"] = _user_with(db, [("teachers", "r", [["code", "=", "T3"]])])
        result = client.get("/api/generic/teachers/name_search").json()
        assert [row[0] for row in result] == [school["teachers"][2]]
        assert client.get("/api/generic/teachers/name_search?q=dupont").json() == []
        # Aucun droit de lecture : aucun nom.
        assert client.get("/api/generic/students/name_search").json() == []


# --- HasResourceConstraint ------------------------------------------------------------------------

class TestResourceConstraint:
    def test_related_fields_generated_from_marked_columns(self, db):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint, resource_constraint_columns

        teacher = [column.name for column in resource_constraint_columns("Teacher")]
        division = [column.name for column in resource_constraint_columns("Division")]
        assert len(teacher) == 18 and len(division) == 14
        assert set(division) < set(teacher)
        for name in teacher:
            assert name in Teacher._fields and getattr(Teacher, name).relation_name == "constraint_record"
        for name in division:
            assert name in Division._fields
        assert "max_presence_days_per_week" not in Division._fields
        assert Teacher.constraint_record.property.mapper.class_ is ResourceConstraint

    def test_written_value_creates_the_row_and_list_reads_it_in_batch(self, db, school):
        for teacher_id in school["teachers"]:
            response = client.patch(f"/api/generic/teachers/{teacher_id}", json={"max_hours_per_day": 6, "half_board_exempt": True})
            assert response.status_code == 200, response.text
            assert response.json()["max_hours_per_day"] == 6
        rows = client.get("/api/generic/teachers").json()["items"]
        assert all(row["max_hours_per_day"] == 6 and row["half_board_exempt"] is True for row in rows)
        count, _ = _count_queries(lambda: client.get("/api/generic/teachers"))
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint
        Teacher.create(db, {"code": "T4", "first_name": "Max", "last_name": "PLUS", "school_id": school["school"]}).update(db, {"max_gap_hours_per_week": 3})
        db.commit()
        assert db.query(ResourceConstraint).count() == 4
        more, _ = _count_queries(lambda: client.get("/api/generic/teachers"))
        assert more == count, "la ligne de contraintes est relue enseignant par enseignant"

    def test_row_deleted_with_its_resource_and_not_inherited(self, db, school):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint

        created = Teacher.create(db, {"code": "T9", "first_name": "Zoé", "last_name": "ZED", "school_id": school["school"]})
        created.update(db, {"max_hours_per_day": 4, "late_start_time": "09:00"})
        db.commit()
        old_id = created.id
        assert client.delete(f"/api/generic/teachers/{old_id}").status_code == 200
        db.expire_all()
        assert db.scalar(select(ResourceConstraint.id).where(ResourceConstraint.resource_type == "Teacher", ResourceConstraint.resource_id == old_id)) is None
        newcomer = Teacher.create(db, {"code": "T10", "first_name": "Néo", "last_name": "NOUVEAU", "school_id": school["school"]})
        db.commit()
        if not is_postgres_backend():
            # SQLite réattribue l'identifiant le plus haut une fois libéré : c'est ce qui rendait la
            # ligne orpheline dangereuse.
            assert newcomer.id == old_id
        row = client.get(f"/api/generic/teachers/{newcomer.id}").json()
        assert row["max_hours_per_day"] is None and row["late_start_time"] is None

    def test_division_row_deleted_too(self, db, school):
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint

        division = db.get(Division, school["divisions"][1])
        division.update(db, {"max_hours_per_day": 7})
        db.commit()
        assert db.query(ResourceConstraint).filter_by(resource_type="Division").count() == 1
        db.query(Student).filter(Student.division_id == division.id).delete()
        db.commit()
        response = client.delete(f"/api/generic/divisions/{division.id}", params={"confirmations": "all"})
        assert response.status_code == 200, response.text
        db.expire_all()
        assert db.query(ResourceConstraint).filter_by(resource_type="Division").count() == 0

    def test_orphan_cleanup_migration(self, db, school):
        from backend.app.modules.timetable_base.migrations.v1_12_0.pre_delete_orphan_resource_constraints import (
            migrate,
        )
        from backend.app.modules.timetable_base.models.constraint import ResourceConstraint

        kept = school["teachers"][0]
        # Base d'avant la règle `uq_resource_constraints_resource` (GEN-6 point 2) : le script, joué
        # avant l'ajout automatique du schéma, retire les doublons qu'elle refuserait.
        db.commit()
        if test_engine.dialect.name == "sqlite":
            drop_sqlite_unique_constraint(test_engine, "resource_constraints", "uq_resource_constraints_resource")
        else:
            db.execute(text('ALTER TABLE resource_constraints DROP CONSTRAINT "uq_resource_constraints_resource"'))
            db.commit()
        for resource_type, resource_id in (("Teacher", kept), ("Teacher", 9999), ("Division", 9999), ("Teacher", kept), ("Classroom", 9999)):
            db.execute(ResourceConstraint.__table__.insert().values(resource_type=resource_type, resource_id=resource_id, half_board_exempt=False))
        db.commit()
        first = db.scalar(select(ResourceConstraint.id).where(ResourceConstraint.resource_id == kept).order_by(ResourceConstraint.id))
        migrate(db, "1.11.0")
        db.commit()
        left = sorted((r.resource_type, r.resource_id, r.id) for r in db.query(ResourceConstraint))
        assert left == [("Classroom", 9999, left[0][2]), ("Teacher", kept, first)]
