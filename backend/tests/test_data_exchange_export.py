"""
Export générique (core/data_exchange/export.py, fields.py) — voir architecture.md § 29.
"""
import json

import pytest
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.app.core.data_exchange import formats
from backend.app.core.data_exchange.export import export_table
from backend.app.core.data_exchange.fields import field_map, model_fields, resolve_path
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import AccessDeniedError, Base
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Group, Partition
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

# Données de départ propres au module français (`School.uai`, ajouté par base_school_french) :
# fichier ignoré dans la passe « sans module » (architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def data(db):
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id})
    ada = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id, "gender": "F"})
    bob = Teacher.create(db, {"code": "T2", "first_name": "Bob", "last_name": "=Caché", "school_id": school.id})
    partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": division.id})
    german = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
    spanish = ClassPart.create(db, {"partition_id": partition.id, "name": "Espagnol"})
    group = Group.create(db, {"name": "LV2", "class_part_ids": [german.id, spanish.id]})
    db.commit()
    return {"school": school.id, "division": division.id, "ada": ada.id, "bob": bob.id,
            "partition": partition.id, "german": german.id, "spanish": spanish.id, "group": group.id}


def _restricted_user(db, grants):
    user = User.create(db, {"first_name": "R", "last_name": "R", "email": None})
    group = ResGroup.create(db, {"name": f"G{user.id}"})
    group.update(db, {"user_ids": [user.id]})
    for model, domain in grants:
        IrModelAccess.create(db, {"model": model, "group_id": group.id, "perm_read": True,
                                  "domain": json.dumps(domain) if domain is not None else None})
    db.commit()
    db.skolastix_user_id = user.id
    return user


class TestCatalogue:
    def test_labels_are_the_translated_labels_of_the_model(self, db):
        fields = field_map(Teacher)
        assert fields["last_name"].label == "Nom de famille"
        assert fields["school_id"].kind == "many2one" and fields["school_id"].target is School

    def test_private_binary_and_technical_columns_are_left_out(self, db):
        names = {f.name for f in model_fields(Teacher)}
        assert "photo" not in names and "id" not in names
        # Même photo que l'enseignant sur l'élève et le personnel (widget many2one_avatar) : jamais
        # exportée, jamais copiée avec la fiche.
        from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
        from backend.app.modules.base_school.models.student import Student
        for model in (Student, NonTeachingStaff):
            assert "photo" not in {f.name for f in model_fields(model)}
            info = model.__table__.c.photo.info
            assert info["type"] == "binary" and info["widget"] == "image" and info["copy"] is False
            assert model.__table__.c.photo_diffusion_authorized.server_default is not None
        assert not any(f.name == "password_hash" for f in model_fields(__import__(
            "backend.app.core.models.user", fromlist=["UserIdentityProvider"]).UserIdentityProvider))

    def test_audit_and_computed_fields_are_exportable_but_not_importable(self, db):
        fields = field_map(ClassPart)
        assert fields["create_date"].exportable and not fields["create_date"].importable
        assert fields["display_name"].kind == "computed" and not fields["display_name"].importable

    def test_a_field_added_by_a_module_extension_is_listed(self, db):
        # max_hours_per_day : champ lié ajouté à Teacher par le module timetable_base.
        assert field_map(Teacher)["max_hours_per_day"].kind == "related"

    def test_collections_and_paths(self, db):
        fields = field_map(ClassPart)
        assert fields["group_ids"].kind == "many2many"
        assert fields["student_link_ids"].kind == "one2many"
        path = resolve_path(Teacher, "school_id/name")
        assert [step.name for step in path.steps] == ["school_id"] and path.leaf.name == "name"
        assert resolve_path(Teacher, "school_id/id").external_id
        with pytest.raises(ValueError, match="pas une relation"):
            resolve_path(Teacher, "last_name/name")
        with pytest.raises(ValueError, match="inconnu"):
            resolve_path(Teacher, "inexistant")


class TestValues:
    def test_display_values(self, db, data):
        table = export_table(db, Teacher, paths=["last_name", "school_id", "gender"], ids=[data["ada"]])
        assert table.header == ["Nom de famille", "Établissement Principal", "Sexe"]
        assert table.rows == [["Lovelace", "Collège Test", "Féminin"]]

    def test_labels_of_the_screen_take_precedence(self, db, data):
        table = export_table(db, Teacher, paths=["last_name"], ids=[data["ada"]], labels={"last_name": "Nom d'usage"})
        assert table.header == ["Nom d'usage"]

    def test_requested_order_is_kept(self, db, data):
        table = export_table(db, Teacher, paths=["first_name"], ids=[data["bob"], data["ada"]])
        assert [row[0] for row in table.rows] == ["Bob", "Ada"]

    def test_many2many_and_computed_and_related(self, db, data):
        group = export_table(db, Group, paths=["name", "class_part_ids"], ids=[data["group"]])
        assert group.rows == [["LV2", "6ème A - Allemand, 6ème A - Espagnol"]]  # noms affichés des parties
        part = export_table(db, ClassPart, paths=["display_name", "division_id"], ids=[data["german"]])
        assert part.rows[0][1] == "6ème A"  # champ lié vers une classe : son nom, pas son identifiant

    def test_following_a_relation(self, db, data):
        table = export_table(db, ClassPart, paths=["name", "partition_id/division_id/name"], ids=[data["german"]])
        assert table.rows == [["Allemand", "6ème A"]]
        assert table.header[1] == "partition_id / division_id / Nom de la classe"

    def test_formula_like_values_are_neutralized_in_the_file(self, db, data):
        table = export_table(db, Teacher, paths=["last_name"], ids=[data["bob"]])
        assert "'=Caché" in formats.write("csv", table.header, table.rows).decode("utf-8-sig")

    def test_relations_cost_one_query_per_level_not_per_row(self, db, data):
        for index in range(20):
            ClassPart.create(db, {"partition_id": data["partition"], "name": f"Groupe {index}"})
        db.commit()
        db.expunge_all()
        statements = []
        listener = lambda *args: statements.append(args[2])  # noqa: E731
        event.listen(test_engine, "before_cursor_execute", listener)
        try:
            table = export_table(db, ClassPart, paths=["name", "partition_id/division_id/name"], domain={})
        finally:
            event.remove(test_engine, "before_cursor_execute", listener)
        assert len(table.rows) == 22
        assert len(statements) <= 6


class TestRights:
    def test_designated_rows_outside_the_domain_are_refused(self, db, data):
        _restricted_user(db, [("teachers", [("first_name", "=", "Ada")]), ("schools", None)])
        with pytest.raises(AccessDeniedError):
            export_table(db, Teacher, paths=["last_name"], ids=[data["ada"], data["bob"]])

    def test_a_search_is_filtered_silently(self, db, data):
        _restricted_user(db, [("teachers", [("first_name", "=", "Ada")]), ("schools", None)])
        table = export_table(db, Teacher, paths=["first_name"], domain={})
        assert table.rows == [["Ada"]]

    def test_unreadable_target_gives_an_empty_cell_but_its_name_stays_visible(self, db, data):
        _restricted_user(db, [("teachers", None)])
        table = export_table(db, Teacher, paths=["school_id", "school_id/uai"], ids=[data["ada"]])
        assert table.rows == [["Collège Test", None]]
