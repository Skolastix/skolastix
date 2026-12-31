"""
Moteur d'import générique (core/data_exchange/importer.py) — voir architecture.md § 29.I.
"""
import json
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core.data_exchange.export import export_table
from backend.app.core.data_exchange.fields import field_map
from backend.app.core.data_exchange.formats import Table
from backend.app.core.data_exchange.importer import (
    ImportMappingError,
    convert_scalar,
    import_table,
    suggest_mapping,
)
from backend.app.core.models import IrModelAccess, ResGroup, SystemSetting, User
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.group import ClassPart, Group, Partition
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import is_postgres_backend, make_test_engine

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
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _teachers(db):
    return {t.code: t for t in db.scalars(select(Teacher)).all()}


TEACHER_HEADER = ["code", "first_name", "last_name", "school_id"]


def _import(db, model, header, rows, mapping=None, **kwargs):
    table = Table(header=header, rows=rows)
    return import_table(db, model, table, mapping or suggest_mapping(model, header), **kwargs)


class TestMapping:
    def test_suggested_by_technical_name_then_by_label_ignoring_accents_and_case(self, db):
        assert suggest_mapping(Teacher, ["code", "PRENOM", "nom de famille", "Inconnue", "Établissement principal"]) == \
            ["code", "first_name", "last_name", None, "school_id"]

    def test_a_target_used_twice_is_refused(self, db):
        with pytest.raises(ImportMappingError, match="même champ"):
            _import(db, Teacher, ["a", "b"], [["x", "y"]], mapping=["code", "code"], dry_run=True)

    def test_a_computed_field_cannot_be_imported(self, db):
        with pytest.raises(ImportMappingError, match="ne peut pas être importé"):
            _import(db, ClassPart, ["Nom"], [["x"]], mapping=["display_name"], dry_run=True)

    def test_unknown_column_is_reported_and_ignored(self, db):
        report = _import(db, Teacher, TEACHER_HEADER + ["Commentaire"], [["T1", "Ada", "Lovelace", "Collège Test", "x"]],
                         mapping=TEACHER_HEADER + [None], dry_run=True)
        assert report.warnings and "Commentaire" in report.warnings[0].message
        assert not report.errors


class TestCreateAndUpdate:
    def test_creation_without_id_column_gives_auto_identifiers(self, db):
        report = _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "Lovelace", "Collège Test"]], dry_run=False)
        assert report.applied and report.created == 1
        assert _teachers(db)["T1"].external_id.startswith("__auto__.teachers_")

    def test_reimporting_a_compatible_export_updates_without_duplicates(self, db):
        _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "Lovelace", "Collège Test"]], dry_run=False)
        db.commit()
        teacher = _teachers(db)["T1"]
        table = export_table(db, Teacher, paths=TEACHER_HEADER, ids=[teacher.id], import_compatible=True)
        table.rows[0][table.header.index("first_name")] = "Augusta"
        report = import_table(db, Teacher, table, suggest_mapping(Teacher, table.header), dry_run=False)
        db.commit()
        assert (report.created, report.updated) == (0, 1)
        assert len(_teachers(db)) == 1 and _teachers(db)["T1"].first_name == "Augusta"

    def test_unknown_identifier_creates_with_it_then_resynchronizes(self, db):
        header = ["id"] + TEACHER_HEADER
        rows = [["logiciel_x.prof_1234", "T1", "Ada", "Lovelace", "Collège Test"]]
        assert _import(db, Teacher, header, rows, dry_run=False).created == 1
        db.commit()
        assert _teachers(db)["T1"].external_id == "logiciel_x.prof_1234"
        rows[0][2] = "Augusta"
        report = _import(db, Teacher, header, rows, dry_run=False)
        db.commit()
        assert (report.created, report.updated) == (0, 1)
        assert _teachers(db)["T1"].first_name == "Augusta"

    def test_same_identifier_twice_in_the_file(self, db):
        header = ["id"] + TEACHER_HEADER
        rows = [["x.1", "T1", "Ada", "L", "Collège Test"], ["x.1", "T2", "Bob", "M", "Collège Test"]]
        report = _import(db, Teacher, header, rows, dry_run=False)
        assert {issue.line for issue in report.errors if "deux fois" in issue.message} == {2, 3}
        assert _teachers(db) == {}


class TestRelations:
    def test_many2one_by_exact_name_by_identifier_unknown_and_ambiguous(self, db):
        school = db.scalars(select(School)).one()
        report = _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "L", "collège test"]], dry_run=True)
        assert not report.errors  # à défaut du nom exact : sans tenir compte de la casse
        report = _import(db, Teacher, ["code", "first_name", "last_name", "school_id/id"],
                         [["T1", "Ada", "L", school.external_id]], dry_run=True)
        assert not report.errors
        report = _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "L", "Inconnu"]], dry_run=True)
        assert "aucun enregistrement" in report.errors[0].message
        School.create(db, {"uai": "7654321B", "name": "Collège Test"})
        report = _import(db, Teacher, TEACHER_HEADER, [["T2", "Bob", "M", "Collège Test"]], dry_run=True)
        assert "plusieurs enregistrements" in report.errors[0].message

    def test_many2many_as_a_comma_separated_list(self, db):
        division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": db.scalars(select(School)).first().id})
        partition = Partition.create(db, {"code": "6A-LV", "name": "Langues", "division_id": division.id})
        german = ClassPart.create(db, {"partition_id": partition.id, "name": "Allemand"})
        spanish = ClassPart.create(db, {"partition_id": partition.id, "name": "Espagnol"})
        db.commit()
        names = [german.display_name, spanish.display_name]
        report = _import(db, Group, ["name", "class_part_ids"], [["LV2", ", ".join(names)]], dry_run=False)
        db.commit()
        assert report.applied
        group = db.scalars(select(Group)).one()
        assert sorted(part.name for part in group.class_parts) == ["Allemand", "Espagnol"]


class TestConversions:
    def test_scalars(self, db):
        fields = field_map(Teacher)
        assert convert_scalar(fields["birth_date"], "02/01/2026") == date(2026, 1, 2)
        assert convert_scalar(fields["birth_date"], "2026-01-02") == date(2026, 1, 2)
        assert convert_scalar(fields["max_hsa_duration_minutes"], "1 080,0") == 1080
        assert convert_scalar(fields["is_epp"], "Oui") is True
        assert convert_scalar(fields["is_epp"], "non") is False
        assert convert_scalar(fields["gender"], "Féminin") == "F"
        assert convert_scalar(fields["gender"], "m") == "M"
        assert convert_scalar(fields["code"], 12.0) == "12"
        assert convert_scalar(fields["code"], "  ") is None
        with pytest.raises(ValueError, match="n'est pas une date"):
            convert_scalar(fields["birth_date"], "hier")
        with pytest.raises(ValueError, match="valeur possible"):
            convert_scalar(fields["gender"], "Z")

    def test_conversion_errors_name_the_column_and_line(self, db):
        report = _import(db, Teacher, TEACHER_HEADER + ["birth_date"], [["T1", "A", "B", "Collège Test", "jamais"]], dry_run=True)
        assert report.errors[0].line == 2 and report.errors[0].column == "birth_date"


class TestAllOrNothing:
    def test_one_error_writes_nothing_and_later_errors_are_still_reported(self, db):
        rows = [[f"T{i}", "Prénom", f"Nom{i}", "Collège Test"] for i in range(1, 60)]
        rows[48][3] = "Inconnu"   # ligne 50
        rows[55][3] = "Inconnu"   # ligne 57
        report = _import(db, Teacher, TEACHER_HEADER, rows, dry_run=False)
        assert [issue.line for issue in report.errors] == [50, 57]
        assert not report.applied
        db.commit()
        assert _teachers(db) == {}

    def test_dry_run_writes_nothing_but_reports_constraint_errors(self, db):
        School.create(db, {"uai": "7654321B", "name": "Autre"})
        Teacher.create(db, {"code": "T0", "first_name": "Bob", "last_name": "Dupont", "birth_date": date(2000, 1, 1),
                            "school_id": db.scalars(select(School)).first().id})
        db.commit()
        header = TEACHER_HEADER + ["birth_date"]
        rows = [["T1", "Ada", "Lovelace", "Collège Test", "2001-01-01"], ["T2", "Bob", "Dupont", "Collège Test", "2000-01-01"]]
        report = _import(db, Teacher, header, rows, dry_run=True)
        assert report.created == 1 and "existe déjà" in report.errors[0].message  # @constrains
        db.commit()
        assert set(_teachers(db)) == {"T0"}

    def test_dry_run_on_a_fresh_transaction_really_rolls_back(self, db):
        """Piège SQLite : un SAVEPOINT en première instruction d'une transaction se validait à son RELEASE."""
        db.commit()
        report = _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "L", "Collège Test"]], dry_run=True)
        assert report.created == 1
        db.commit()
        assert _teachers(db) == {}

    def test_row_limit(self, db):
        SystemSetting.create(db, {"key": "DATA_IMPORT_MAX_ROWS", "value": "2"})
        with pytest.raises(ImportMappingError, match="trop long"):
            _import(db, Teacher, TEACHER_HEADER, [["T1", "A", "B", "Collège Test"]] * 3, dry_run=True)

    def test_non_importable_model_is_refused(self, db, monkeypatch):
        monkeypatch.setattr(Teacher, "__importable__", False, raising=False)
        with pytest.raises(ImportMappingError, match="ne peut pas être importée"):
            _import(db, Teacher, TEACHER_HEADER, [["T1", "A", "B", "Collège Test"]], dry_run=True)


class TestOne2many:
    @pytest.fixture
    def partition(self, db):
        division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": db.scalars(select(School)).first().id})
        report = _import(db, Partition, ["code", "name", "division_id", "class_part_ids/name"],
                         [["P1", "Langues", "6ème A", "Allemand"], [None, None, None, "Espagnol"]], dry_run=False)
        assert report.applied, report.errors
        db.commit()
        return db.scalars(select(Partition)).one()

    def test_children_on_following_lines(self, db, partition):
        assert sorted(part.name for part in partition.class_parts) == ["Allemand", "Espagnol"]

    def test_add_and_update_by_default_keeps_children_absent_from_the_file(self, db, partition):
        header = ["id", "class_part_ids/name"]
        report = _import(db, Partition, header, [[partition.external_id, "Italien"]], dry_run=False)
        db.commit()
        assert report.applied and report.removed_children == 0
        db.refresh(partition)
        assert sorted(part.name for part in partition.class_parts) == ["Allemand", "Espagnol", "Italien"]

    def test_replace_removes_children_absent_from_the_file_and_counts_them(self, db, partition):
        german = next(part for part in partition.class_parts if part.name == "Allemand")
        header = ["id", "class_part_ids/id", "class_part_ids/name"]
        rows = [[partition.external_id, german.external_id, "Allemand LV2"]]
        test = _import(db, Partition, header, rows, dry_run=True, replace_children=True)
        assert test.removed_children == 1
        report = _import(db, Partition, header, rows, dry_run=False, replace_children=True)
        db.commit()
        assert report.applied
        db.refresh(partition)
        assert [part.name for part in partition.class_parts] == ["Allemand LV2"]

    def test_round_trip_of_a_compatible_export(self, db, partition):
        table = export_table(db, Partition, paths=["code", "name", "division_id", "class_part_ids/name"], domain={},
                             import_compatible=True)
        assert table.header == ["id", "code", "name", "division_id/id", "class_part_ids/id", "class_part_ids/name"]
        assert table.rows[1][:4] == [None, None, None, None]  # parent sur la première ligne seulement
        table.rows[1][-1] = "Espagnol LV2"
        table.rows.append([None, None, None, None, None, "Italien"])
        report = import_table(db, Partition, table, suggest_mapping(Partition, table.header), dry_run=False)
        db.commit()
        assert (report.created, report.updated) == (0, 1)
        db.refresh(partition)
        assert sorted(part.name for part in partition.class_parts) == ["Allemand", "Espagnol LV2", "Italien"]


class TestImportRights:
    def _restricted(self, db, grants):
        user = User.create(db, {"first_name": "R", "last_name": "R", "email": None})
        group = ResGroup.create(db, {"name": f"G{user.id}"})
        group.update(db, {"user_ids": [user.id]})
        for model, perms, domain in grants:
            IrModelAccess.create(db, {"model": model, "group_id": group.id, "perm_read": "r" in perms,
                                      "perm_write": "w" in perms, "perm_create": "c" in perms,
                                      "domain": json.dumps(domain) if domain is not None else None})
        db.commit()
        db.skolastix_user_id = user.id

    def test_creation_refused_without_create_right(self, db):
        self._restricted(db, [("teachers", "rw", None), ("schools", "r", None)])
        report = _import(db, Teacher, TEACHER_HEADER, [["T1", "Ada", "L", "Collège Test"]], dry_run=True)
        assert "create" in report.errors[0].message or "refusé" in report.errors[0].message

    def test_an_identifier_of_an_unreadable_row_is_refused_without_creating_a_duplicate(self, db):
        db.skolastix_user_id = None
        _import(db, Teacher, ["id"] + TEACHER_HEADER, [["x.cache", "T9", "Caché", "C", "Collège Test"]], dry_run=False)
        db.commit()
        self._restricted(db, [("teachers", "rwc", [("first_name", "!=", "Caché")]), ("schools", "r", None)])
        report = _import(db, Teacher, ["id"] + TEACHER_HEADER, [["x.cache", "T9", "Autre", "C", "Collège Test"]], dry_run=False)
        assert "introuvable" in report.errors[0].message
        db.skolastix_user_id = None
        assert len(db.scalars(select(Teacher)).all()) == 1


@pytest.mark.skipif(not is_postgres_backend(), reason="PostgreSQL non configuré pour les tests")
def test_savepoints_also_work_on_postgresql(db):
    report = _import(db, Teacher, TEACHER_HEADER, [["T1", "A", "B", "Collège Test"], ["T2", "C", "D", "Inconnu"]], dry_run=False)
    assert len(report.errors) == 1
    db.commit()
    assert _teachers(db) == {}


def test_a_missing_required_field_is_named_by_its_label(db):
    report = _import(db, Teacher, ["code", "first_name", "last_name"], [["T1", "Ada", "Lovelace"]], dry_run=True)
    assert report.errors[0].message == "Champ obligatoire manquant : Établissement Principal."
    assert report.errors[0].column == "school_id"
