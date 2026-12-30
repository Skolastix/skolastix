"""
Nom des enregistrements liés renvoyé avec chaque ligne (`relation_names`) et suppression de la
route `/{ressource}/{id}/display_name` — audit d'architecture du 2026-12-29 (SEC-4, FRONT-6
point 1, SEP-5 temps 1), architecture.md § 18.D, core/api/relation_names.py.

Ce que ces tests tiennent :
- un compte sans aucun groupe n'obtient plus aucun nom d'élève (la route n'existe plus, et aucune
  liste ne lui en donne) ;
- un utilisateur qui lit un cours mais pas les professeurs voit le nom du professeur du cours ;
- seuls les identifiants des lignes lisibles sont nommés ;
- le nom des liens se lit en lot : le nombre de requêtes d'une liste ne dépend pas du nombre de
  lignes.
"""
import json
from datetime import date

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.generic import serialize_records, sqla_to_dict
from backend.app.core.api.relation_names import RELATION_NAMES_FIELD, relation_fields
from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.core.models.base import Base
from backend.app.main import app
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base")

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
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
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
    """Utilisateur et son groupe, avec les droits `grants` [(table, perms, domaine)] ; sans
    `grants`, un compte sans AUCUN groupe."""
    user = User.create(db, {"first_name": "Compte", "last_name": "Testé", "email": None})
    if grants:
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


def _all_tables_except(*excluded):
    return [(table, "rwcu", None) for table in Base.metadata.tables if table not in excluded]


@pytest.fixture
def school(db):
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.timetable_base.models.course import Course

    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 60,
    })
    division = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    discipline = Discipline.create(db, {"code": "MATH", "name": "Mathématiques"})
    subject = Subject.create(db, {"code": "MATHS", "short_name": "Maths", "name": "Mathématiques", "discipline_id": discipline.id, "code_nomenclature": "061300"})
    ada = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
    bob = Teacher.create(db, {"code": "T2", "first_name": "Bob", "last_name": "Caché", "school_id": school.id})
    student = Student.create(db, {"first_name": "Arthur", "last_name": "MOREAU", "mef_id": mef.id, "division_id": division.id})
    course_ada = Course.create(db, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 60, "teacher_ids": [ada.id]})
    course_bob = Course.create(db, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [bob.id]})
    db.commit()
    return {
        "school": school.id, "mef": mef.id, "division": division.id, "subject": subject.id,
        "ada": ada.id, "bob": bob.id, "student": student.id,
        "course_ada": course_ada.id, "course_bob": course_bob.id,
        "ada_name": ada.display_name, "bob_name": bob.display_name, "student_name": student.display_name,
    }


def _courses(user_id):
    _ACTING["user_id"] = user_id
    response = client.get("/api/generic/courses?skip=0&limit=500")
    assert response.status_code == 200, response.text
    return {row["id"]: row for row in response.json()["items"]}


class TestContract:
    def test_many2one_and_many2many_names_are_pairs_like_odoo(self, db, school):
        rows = _courses(_user_with(db, _all_tables_except()))
        row = rows[school["course_ada"]]
        # Valeurs inchangées : le contrat existant du front tient.
        assert row["subject_id"] == school["subject"]
        assert row["teacher_ids"] == [school["ada"]]
        names = row[RELATION_NAMES_FIELD]
        assert names["subject_id"] == [school["subject"], "Mathématiques"]
        assert names["school_id"] == [school["school"], "Collège Test"]
        assert names["teacher_ids"] == [[school["ada"], school["ada_name"]]]

    def test_single_record_routes_carry_the_names_too(self, db, school):
        _ACTING["user_id"] = _user_with(db, _all_tables_except())
        row = client.get(f"/api/generic/courses/{school['course_ada']}").json()
        assert row[RELATION_NAMES_FIELD]["teacher_ids"] == [[school["ada"], school["ada_name"]]]

    def test_owned_one2many_is_not_named(self):
        from backend.app.modules.timetable_base.models.course import Course
        names = {field.name for field in relation_fields(Course)}
        assert {"subject_id", "teacher_ids", "school_id"} <= names
        assert "classroom_requirement_ids" not in names  # relation possédée : lue depuis l'enfant

    def test_relation_names_is_a_hidden_read_only_field_of_the_read_schema(self):
        schema = app.openapi()["components"]["schemas"]
        prop = schema["courses_ReadPayload"]["properties"][RELATION_NAMES_FIELD]
        assert prop["hidden"] is True and prop["readOnly"] is True
        assert RELATION_NAMES_FIELD not in schema["courses_UpdatePayload"]["properties"]
        assert RELATION_NAMES_FIELD not in schema["courses_CreatePayload"]["properties"]

    def test_record_without_session_has_no_names(self):
        assert RELATION_NAMES_FIELD not in sqla_to_dict(Teacher(code="X", first_name="A", last_name="B"))


class TestDisplayNameRouteIsGone:
    def test_no_display_name_route_is_registered(self):
        paths = {getattr(route, "path", "") for route in app.routes}
        assert not any(path.endswith("/display_name") for path in paths)

    def test_account_without_any_group_gets_no_student_name(self, db, school):
        _ACTING["user_id"] = _user_with(db, [])
        listing = client.get("/api/generic/students")
        assert listing.status_code == 200
        assert listing.json()["total"] == 0
        assert school["student_name"] not in listing.text
        assert client.get(f"/api/generic/students/{school['student']}/display_name").status_code == 404
        single = client.get(f"/api/generic/students/{school['student']}")
        assert single.status_code == 404
        assert "MOREAU" not in single.text
        # Aucune autre liste ne lui donne le nom par un lien : il ne lit aucune ligne.
        for resource in ("student_specialty_choices", "courses", "divisions"):
            response = client.get(f"/api/generic/{resource}")
            assert response.status_code == 200
            assert "MOREAU" not in response.text


class TestReadRules:
    def test_teacher_name_shown_in_a_readable_course_without_any_right_on_teachers(self, db, school):
        user_id = _user_with(db, _all_tables_except("teachers"))
        rows = _courses(user_id)
        row = rows[school["course_ada"]]
        # Le lien appartient au cours lisible : il ne disparaît pas, et il a son nom.
        assert row["teacher_ids"] == [school["ada"]]
        assert row[RELATION_NAMES_FIELD]["teacher_ids"] == [[school["ada"], school["ada_name"]]]
        # Le professeur lui-même reste illisible.
        assert client.get("/api/generic/teachers").json()["total"] == 0
        assert client.get(f"/api/generic/teachers/{school['ada']}").status_code == 404

    def test_hidden_teacher_keeps_its_name_in_the_course_row(self, db, school):
        user_id = _user_with(db, _all_tables_except("teachers") + [("teachers", "r", [("last_name", "!=", "Caché")])])
        rows = _courses(user_id)
        assert rows[school["course_bob"]][RELATION_NAMES_FIELD]["teacher_ids"] == [[school["bob"], school["bob_name"]]]

    def test_only_ids_of_readable_rows_are_named(self, db, school):
        user_id = _user_with(db, _all_tables_except("courses", "teachers")
                             + [("courses", "r", [("duration_minutes", "=", 60)])])
        _ACTING["user_id"] = user_id
        response = client.get("/api/generic/courses")
        assert [row["id"] for row in response.json()["items"]] == [school["course_ada"]]
        assert school["ada_name"] in response.text
        assert "Caché" not in response.text  # Bob n'est le professeur que d'un cours illisible

    def test_many2one_to_an_unreadable_target_is_named(self, db, school):
        _ACTING["user_id"] = _user_with(db, _all_tables_except("subjects", "schools"))
        rows = _courses(_ACTING["user_id"])
        names = rows[school["course_ada"]][RELATION_NAMES_FIELD]
        assert names["subject_id"] == [school["subject"], "Mathématiques"]
        assert names["school_id"] == [school["school"], "Collège Test"]


class TestCost:
    """
    Les noms des liens se lisent en lot : leur coût ne dépend pas du nombre de lignes. Mesuré à
    l'intérieur de `attach_relation_names` seul — le reste de la liste des cours coûte encore des
    requêtes par ligne (champs calculés du cours, audit BACK-2, vague 2), hors du sujet ici.
    """

    def _names_cost(self, monkeypatch, user_id):
        from backend.app.core.api import relation_names

        statements = []
        original = relation_names.attach_relation_names

        def count(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        def measured(db, records, rows, **kwargs):
            event.listen(test_engine, "before_cursor_execute", count)
            try:
                original(db, records, rows, **kwargs)
            finally:
                event.remove(test_engine, "before_cursor_execute", count)

        monkeypatch.setattr(relation_names, "attach_relation_names", measured)
        rows = _courses(user_id)
        monkeypatch.setattr(relation_names, "attach_relation_names", original)
        return len(statements), list(rows.values())

    @pytest.mark.parametrize("restricted", [False, True])
    def test_names_cost_does_not_grow_with_the_number_of_rows(self, db, school, monkeypatch, restricted):
        from backend.app.modules.timetable_base.models.course import Course

        grants = _all_tables_except("teachers") if restricted else _all_tables_except()
        user_id = _user_with(db, grants)
        self._names_cost(monkeypatch, user_id)  # premier passage : droits mis en cache
        small, _ = self._names_cost(monkeypatch, user_id)
        for index in range(30):
            teacher = Teacher.create(db, {"code": f"N{index}", "first_name": "Prof", "last_name": f"N{index}", "school_id": school["school"]})
            Course.create(db, {"school_id": school["school"], "subject_id": school["subject"], "duration_minutes": 30, "teacher_ids": [teacher.id]})
        db.commit()
        large, items = self._names_cost(monkeypatch, user_id)
        assert len(items) == 32
        assert all(len(row[RELATION_NAMES_FIELD]["teacher_ids"]) == 1 for row in items)
        assert large == small
        # Au plus une requête par modèle cible et, pour un utilisateur restreint, la relecture
        # système des lignes (une) et de chacun de leurs many2many (une par relation).
        fields = relation_fields(Course)
        bound = len({field.target for field in fields})
        if restricted:
            bound += 1 + sum(1 for field in fields if field.link)
        assert large <= bound


    def test_relations_read_by_the_target_names_are_loaded_in_batch(self, db, school):
        """Le nom d'une partie de classe lit sa partition et la classe de celle-ci
        (`_display_name_depends`) : chargées en lot avec les cibles, pas une fois par partie
        nommée. Mesuré sur une session neuve, sans rien en cache."""
        from backend.app.core.api.relation_names import _read_names
        from backend.app.modules.base_school.models.group import ClassPart, Partition

        def add_parts(count, start):
            ids = []
            for index in range(start, start + count):
                partition = Partition.create(db, {"code": f"P{index}", "name": f"Partition {index}", "division_id": school["division"]})
                ids.append(ClassPart.create(db, {"partition_id": partition.id, "name": f"Partie {index}"}).id)
            db.commit()
            return ids

        def cost(ids):
            statements = []
            listener = lambda *args: statements.append(args[2])  # noqa: E731
            session = TestSessionLocal()
            event.listen(test_engine, "before_cursor_execute", listener)
            try:
                names = _read_names(session, {ClassPart: set(ids)})
            finally:
                event.remove(test_engine, "before_cursor_execute", listener)
                session.close()
            return len(statements), names[ClassPart]

        few = add_parts(2, 0)
        small, _ = cost(few)
        many = few + add_parts(20, 2)
        large, names = cost(many)
        assert len(names) == 22
        assert all(name.startswith("6e A - Partie") for name in names.values())
        assert large == small


class TestDisplayNameDepends:
    def test_every_declared_path_is_a_chain_of_relations(self):
        """Un chemin de `_display_name_depends` qui ne désigne pas une relation serait ignoré sans
        un mot (display_name_loader_options) : la liste des cas où le nom coûte une requête par
        enregistrement reviendrait en silence."""
        from backend.app.core.api.generic import MODEL_MAP

        broken = []
        for model in set(MODEL_MAP.values()):
            for path in getattr(model, "_display_name_depends", None) or ():
                current = model
                for key in path.split("."):
                    prop = getattr(getattr(current, key, None), "property", None)
                    if prop is None or not hasattr(prop, "mapper"):
                        broken.append(f"{model.__name__}: {path}")
                        break
                    current = prop.mapper.class_
        assert not broken, broken

    def test_default_name_depends_on_required_relations_only_without_name(self):
        from backend.app.modules.base_school.models.teacher import TeacherDiscipline

        assert TeacherDiscipline.display_name_depends() == ("teacher", "discipline")
        assert School.display_name_depends() == ()


class TestSerializeRecords:
    def test_batch_and_single_serialization_agree(self, db, school):
        teachers = db.query(Teacher).order_by(Teacher.id).all()
        batch = serialize_records(teachers, db, binaries=True)
        assert batch == [sqla_to_dict(teacher) for teacher in teachers]
        # Une liste ne porte pas les colonnes binaires (la photo, architecture.md § 15.AR) : c'est
        # sa seule différence avec la fiche.
        assert serialize_records(teachers, db) == [{k: v for k, v in row.items() if k != "photo"} for row in batch]
        assert batch[0][RELATION_NAMES_FIELD]["school_id"] == [school["school"], "Collège Test"]
