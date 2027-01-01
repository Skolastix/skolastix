"""
Unicité déclarative des modèles (`_unique`, core/models/unique.py ; audit d'architecture GEN-6
point 2 ; architecture.md § 5.I) : la déclaration devient une contrainte en base nommée, une
violation est reconnue sous SQLite et sous PostgreSQL et porte le message traduit de la règle, par
l'ORM, par l'API, par l'import générique et contre deux écritures simultanées ; la mise à niveau
crée les contraintes manquantes et refuse une table qui a déjà des doublons.

Les modèles métier (villes, enseignants) servent de cobayes au mécanisme du socle.
"""
import uuid
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import UniqueConstraint, create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.i18n import gettext, use_language
from backend.app.core.models.base import Base
from backend.app.core.models.unique import (
    UniqueViolation,
    UniqueViolationError,
    add_unique_table_args,
    parse_unique_violation,
    register_unique_rules,
    unique_rule,
    unique_rules,
    unique_violation_error,
    unique_violation_message,
)
from backend.app.core.modules.manifest import ModuleError
from backend.app.core.modules.schema import DuplicateRowsError, add_missing_schema, missing_schema
from backend.app.main import app
from backend.tests.db_test_utils import (
    drop_sqlite_unique_constraint,
    make_admin_user_override,
    make_test_engine,
    postgres_server_available,
)

pytestmark = pytest.mark.requires_modules("base_school")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def postgres_engine():
    """Base PostgreSQL jetable (schéma complet), supprimée à la fin du test."""
    if not postgres_server_available():
        pytest.skip("PostgreSQL local indisponible")
    name = f"skolastix_unique_{uuid.uuid4().hex[:8]}"
    admin = create_engine("postgresql+psycopg://@/postgres?host=/var/run/postgresql", isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(f"postgresql+psycopg://@/{name}?host=/var/run/postgresql")
    try:
        Base.metadata.create_all(bind=engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        admin.dispose()


@pytest.fixture
def sqlite_file_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'unique.db'}")
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _school(db, name="Collège", uai="0750001A"):
    from backend.app.modules.base_school.models.school import School

    vals = {"name": name}
    if "uai" in School.__table__.columns:  # module base_school_french : code UAI obligatoire
        vals["uai"] = uai
    return School.create(db, vals)


def _teacher(db, school, code, last_name="DUPONT", first_name="Marc", birth_date=date(1980, 5, 1)):
    from backend.app.modules.base_school.models.teacher import Teacher

    return Teacher.create(db, {"code": code, "last_name": last_name, "first_name": first_name,
                               "birth_date": birth_date, "school_id": school.id})


def _city(db, name="Lyon", zip_code="69001"):
    from backend.app.modules.base_school.models.ref_city import RefCity

    return RefCity.create(db, {"name": name, "zip_code": zip_code})


CITY_MESSAGE = "Une ville du même nom avec le même code postal existe déjà."
TEACHER_MESSAGE = "Un enseignant avec le même nom, prénom et date de naissance existe déjà."


# --------------------------------------------------------------------------------------------
# Déclaration
# --------------------------------------------------------------------------------------------

class TestDeclaration:
    def test_every_rule_is_a_named_constraint_of_its_table(self):
        rules = unique_rules()
        assert len(rules) >= 20
        for rule in rules:
            table = Base.metadata.tables[rule.table]
            constraint = next(c for c in table.constraints if isinstance(c, UniqueConstraint) and c.name == rule.name)
            assert tuple(column.name for column in constraint.columns) == rule.columns

    def test_the_hand_written_checks_are_gone(self):
        """Plus de requête de vérification avant l'écriture (audit GEN-6 point 2). La paire de sites,
        exception de l'audit, a perdu la sienne à son tour (décision n° 18, testé dans
        timetable_base/tests/test_sites.py, le modèle relevant de timetable_base)."""
        from backend.app.modules.base_school.models.mef import MefDivision, MefService
        from backend.app.modules.base_school.models.ref_city import RefCity
        from backend.app.modules.base_school.models.service import Service
        from backend.app.modules.base_school.models.student import (
            StudentClassPartLink,
            StudentParentLink,
            StudentSpecialtyChoice,
        )
        from backend.app.modules.base_school.models.teacher import Teacher

        for model, method in [
            (MefService, "_check_unique_mef_subject_pair"), (MefDivision, "_check_unique_mef_division"),
            (Service, "_check_unique_mef_service_mef_division_pair"), (Teacher, "_check_identity_unique"),
            (RefCity, "_check_name_zip_code_unique"), (StudentSpecialtyChoice, "_check_unique_student_subject"),
            (StudentParentLink, "_check_unique_student_parent"), (StudentClassPartLink, "_check_unique_triplet"),
        ]:
            assert not hasattr(model, method), f"{model.__name__}.{method}"
            assert model._unique, model.__name__

    def test_the_existing_constraints_keep_their_names(self):
        for name in ["uq_custom_filter_user_resource_name", "uq_data_import_mapping_resource_signature",
                     "uq_export_template_user_resource_name", "uq_user_identity_provider_subject", "uq_class_part_pair",
                     "uq_periods_type_school_code"]:
            assert unique_rule(name) is not None, name

    @pytest.mark.parametrize("entries, error", [
        ([("uq_x", ("a",))], "chaque règle"),
        ([("uq_x", (), "Message.")], "au moins une colonne"),
        ([("uq_x", ("a",), "")], "message"),
        ([("x" * 64, ("a",), "Message.")], "nom de contrainte invalide"),
    ])
    def test_invalid_declarations_are_refused(self, entries, error):
        model = type("Bad", (), {"__tablename__": "bad", "_unique": entries})
        with pytest.raises(TypeError, match=error):
            add_unique_table_args(model)

    def test_constraints_are_added_to_the_table_args(self):
        from sqlalchemy import CheckConstraint

        check = CheckConstraint("a < b", name="ck")
        model = type("Good", (), {"__tablename__": "good", "_unique": [("uq_good", ("a", "b"), "Message.")],
                                  "__table_args__": (check, {"comment": "c"})})
        add_unique_table_args(model)
        assert model.__table_args__[0] is check and model.__table_args__[-1] == {"comment": "c"}
        assert model.__table_args__[1].name == "uq_good"

    def test_a_constraint_declared_twice_is_refused(self):
        model = type("Twice", (), {"__tablename__": "twice", "_unique": [("uq_twice", ("a",), "Message.")],
                                   "__table_args__": (UniqueConstraint("a", name="uq_twice"),)})
        with pytest.raises(TypeError, match="deux fois"):
            add_unique_table_args(model)

    def test_two_rules_on_the_same_columns_are_refused(self):
        model = type("Same", (), {"__table__": SimpleNamespace(name="ref_cities"),
                                  "_unique": [("uq_other_name", ("zip_code", "name"), "Message.")]})
        with pytest.raises(TypeError, match="mêmes colonnes"):
            register_unique_rules(model)

    def test_a_module_cannot_declare_a_rule_on_another_modules_model(self):
        from backend.app.core.modules.extension import apply_extension
        from backend.app.modules.base_school.models.ref_city import RefCity

        extension = type("RefCityUnique", (), {"__module__": "backend.app.modules.demo.models.ref_city",
                                               "_unique": [("uq_demo", ("name",), "Message.")]})
        with pytest.raises(ModuleError, match="_unique"):
            apply_extension(RefCity, extension)


# --------------------------------------------------------------------------------------------
# Reconnaître une violation, message traduit
# --------------------------------------------------------------------------------------------

def _sqlite_error(table, columns):
    return IntegrityError("INSERT …", {}, Exception(f"UNIQUE constraint failed: {', '.join(f'{table}.{c}' for c in columns)}"))


class _PostgresDiag(SimpleNamespace):
    pass


class _PostgresError(Exception):
    def __init__(self, sqlstate, constraint_name=None, table_name=None, detail=None):
        super().__init__(f'duplicate key value violates unique constraint "{constraint_name}"\nDETAIL:  {detail}')
        self.sqlstate = sqlstate
        self.diag = _PostgresDiag(constraint_name=constraint_name, table_name=table_name, message_detail=detail)


class TestRecognition:
    @pytest.mark.parametrize("rule", unique_rules(), ids=lambda rule: rule.name)
    def test_each_rule_is_recognised_and_its_message_translated(self, rule):
        """Sous SQLite (table et colonnes, dans n'importe quel ordre) comme sous PostgreSQL (nom), et
        chaque message a sa traduction anglaise."""
        for columns in (rule.columns, tuple(reversed(rule.columns))):
            violation = parse_unique_violation(_sqlite_error(rule.table, columns))
            assert violation.rule == rule
        postgres = IntegrityError("INSERT …", {}, _PostgresError("23505", rule.name, rule.table, "Key (x)=(1) already exists."))
        assert parse_unique_violation(postgres).rule == rule
        error = unique_violation_error(postgres)
        assert isinstance(error, ValueError) and error.code == "UNIQUE_VIOLATION" and error.status == 400
        assert error.message == rule.message
        assert error.details == {"constraint": rule.name, "columns": list(rule.columns)}
        with use_language("en"):
            english = unique_violation_message(UniqueViolation(rule.table, rule.columns, rule))
        assert english != rule.message and english == gettext(rule.message, "en")

    def test_postgres_without_a_known_name_falls_back_on_table_and_key(self):
        error = _PostgresError("23505", "ix_teachers_code", "teachers", "Key (code)=(T1) already exists.")
        violation = parse_unique_violation(IntegrityError("…", {}, error))
        assert violation.rule is None and (violation.table, violation.columns) == ("teachers", ("code",))
        assert unique_violation_message(violation) == \
            "La valeur du champ « Code Enseignant » est déjà utilisée par un autre enregistrement."
        with use_language("en"):
            english = unique_violation_message(violation)
        assert english != unique_violation_message(violation) and gettext("Code Enseignant", "en") in english

    def test_postgres_composite_key_matches_the_rule_by_columns(self):
        error = _PostgresError("23505", "some_other_name", "ref_cities", 'Key (name, zip_code)=(Lyon, 69001) already exists.')
        assert parse_unique_violation(IntegrityError("…", {}, error)).rule == unique_rule("uq_ref_cities_name_zip_code")

    @pytest.mark.parametrize("original", [
        Exception("FOREIGN KEY constraint failed"),
        Exception("NOT NULL constraint failed: teachers.last_name"),
        _PostgresError("23503", "fk_x", "teachers", "Key (school_id)=(9) is not present."),
        _PostgresError("23502", None, "teachers", None),
    ])
    def test_other_integrity_errors_are_not_unique_violations(self, original):
        assert unique_violation_error(IntegrityError("…", {}, original)) is None

    def test_undeclared_composite_unique_gets_a_message_from_its_labels(self):
        violation = UniqueViolation("ref_cities", ("country_id", "zip_code"), None)
        assert unique_violation_message(violation) == \
            "Cette combinaison de valeurs (« Pays », « Code postal ») est déjà utilisée par un autre enregistrement."

    def test_unknown_table_gets_the_code_description(self):
        violation = parse_unique_violation(_sqlite_error("ir_modules", ["name"]))
        assert unique_violation_message(violation) == "Un enregistrement avec les mêmes valeurs existe déjà."
        with use_language("en"):
            assert unique_violation_message(violation) == gettext("Un enregistrement avec les mêmes valeurs existe déjà.", "en")
        assert gettext("Un enregistrement avec les mêmes valeurs existe déjà.", "en") != "Un enregistrement avec les mêmes valeurs existe déjà."


# --------------------------------------------------------------------------------------------
# En base : ORM, API, import, écritures simultanées
# --------------------------------------------------------------------------------------------

class TestWrites:
    def test_create_and_update_raise_the_rule_message(self, db_session):
        _city(db_session)
        with pytest.raises(UniqueViolationError, match=CITY_MESSAGE) as caught:
            _city(db_session)
        assert caught.value.details["constraint"] == "uq_ref_cities_name_zip_code"
        db_session.rollback()
        _city(db_session, "Lyon", "69001")
        other = _city(db_session, "Lyon", "69002")
        with pytest.raises(UniqueViolationError, match=CITY_MESSAGE):
            other.update(db_session, {"zip_code": "69001"})

    def test_null_values_are_distinct(self, db_session):
        """Sans date de naissance, deux homonymes ne sont pas contrôlés (comme avant) ; une ville sans
        code postal non plus (deux NULL sont distincts pour la base)."""
        school = _school(db_session)
        _teacher(db_session, school, "T1", birth_date=None)
        _teacher(db_session, school, "T2", birth_date=None)
        _city(db_session, "PARIS", None)
        _city(db_session, "PARIS", None)
        _teacher(db_session, school, "T3")
        db_session.commit()
        with pytest.raises(UniqueViolationError, match=TEACHER_MESSAGE):
            _teacher(db_session, school, "T4")

    def test_no_query_is_spent_on_a_check_before_writing(self, db_session):
        """La création d'une ville ne lit plus la table pour chercher un doublon."""
        from sqlalchemy import event

        statements = []
        listener = lambda conn, cursor, statement, *args: statements.append(statement)  # noqa: E731
        event.listen(test_engine, "before_cursor_execute", listener)
        try:
            _city(db_session, "Nantes", "44000")
        finally:
            event.remove(test_engine, "before_cursor_execute", listener)
        assert not [s for s in statements if s.lstrip().upper().startswith("SELECT") and "FROM ref_cities" in s
                    and "WHERE ref_cities.name" in s]

    def test_generic_import_reports_the_rule_message(self, db_session):
        from backend.app.core.data_exchange.formats import Table
        from backend.app.core.data_exchange.importer import import_table, suggest_mapping
        from backend.app.modules.base_school.models.ref_city import RefCity

        _city(db_session, "Lyon", "69001")
        db_session.commit()
        header = ["name", "zip_code"]
        rows = [["Lyon", "69001"], ["Brest", "29200"], ["Brest", "29200"]]
        report = import_table(db_session, RefCity, Table(header=header, rows=rows), suggest_mapping(RefCity, header), dry_run=True)
        assert [(issue.line, issue.message) for issue in report.errors] == [(2, CITY_MESSAGE), (4, CITY_MESSAGE)]

    def test_concurrent_writes_are_refused_by_the_database_sqlite(self, sqlite_file_engine):
        self._concurrent(sqlite_file_engine)

    def test_concurrent_writes_are_refused_by_the_database_postgresql(self, postgres_engine):
        self._concurrent(postgres_engine)

    @staticmethod
    def _concurrent(engine):
        """L'ancien contrôle (« chercher un doublon, puis écrire ») ne voyait pas l'écriture d'une
        autre session validée entre-temps : la base, si."""
        from backend.app.modules.base_school.models.ref_city import RefCity

        Session = sessionmaker(bind=engine)
        first, second = Session(), Session()
        try:
            assert second.scalars(select(RefCity).where(RefCity.name == "Lyon")).first() is None  # « pas de doublon »
            _city(first, "Lyon", "69001")
            first.commit()
            with pytest.raises(UniqueViolationError, match=CITY_MESSAGE):
                _city(second, "Lyon", "69001")
            second.rollback()
            assert second.query(RefCity).filter(RefCity.name == "Lyon").count() == 1
        finally:
            first.close()
            second.close()

    def test_postgresql_names_the_violated_rule(self, postgres_engine):
        Session = sessionmaker(bind=postgres_engine)
        with Session() as db:
            school = _school(db)
            _teacher(db, school, "T1")
            with pytest.raises(UniqueViolationError, match=TEACHER_MESSAGE) as caught:
                _teacher(db, school, "T2")
            assert caught.value.details == {"constraint": "uq_teachers_identity",
                                            "columns": ["last_name", "first_name", "birth_date"]}


class TestThroughTheApi:
    @pytest.fixture
    def client(self, db_session):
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

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(current_db_user, None)

    def test_duplicate_through_the_generic_route_is_unique_violation(self, client):
        assert client.post("/api/generic/ref_cities", json={"name": "Lyon", "zip_code": "69001"}).status_code == 200
        response = client.post("/api/generic/ref_cities", json={"name": "Lyon", "zip_code": "69001"})
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == "UNIQUE_VIOLATION" and body["message"] == CITY_MESSAGE
        assert body["details"]["constraint"] == "uq_ref_cities_name_zip_code"
        english = client.post("/api/generic/ref_cities", json={"name": "Lyon", "zip_code": "69001"},
                              headers={"Accept-Language": "en-GB,en"}).json()
        assert english["code"] == "UNIQUE_VIOLATION"
        assert english["message"] == gettext(CITY_MESSAGE, "en") != CITY_MESSAGE

    def test_update_through_the_generic_route(self, client):
        client.post("/api/generic/ref_cities", json={"name": "Lyon", "zip_code": "69001"})
        other = client.post("/api/generic/ref_cities", json={"name": "Lyon", "zip_code": "69002"}).json()
        response = client.patch(f"/api/generic/ref_cities/{other['id']}", json={"zip_code": "69001"})
        assert response.status_code == 400 and response.json()["code"] == "UNIQUE_VIOLATION"


# --------------------------------------------------------------------------------------------
# Mise à niveau d'une base existante (core/modules/schema.py)
# --------------------------------------------------------------------------------------------

class TestUpgrade:
    def test_sqlite_missing_constraint_is_created_after_checking_duplicates(self, sqlite_file_engine):
        engine = sqlite_file_engine
        drop_sqlite_unique_constraint(engine, "ref_cities", "uq_ref_cities_name_zip_code")
        drop_sqlite_unique_constraint(engine, "teachers", "uq_teachers_identity")
        with engine.begin() as connection:
            assert {"contrainte d'unicité uq_ref_cities_name_zip_code", "contrainte d'unicité uq_teachers_identity"} \
                <= set(missing_schema(connection, Base.metadata))
            connection.execute(text("INSERT INTO ref_cities (id, name, zip_code) VALUES (1, 'Lyon', '69001'), "
                                    "(2, 'Lyon', '69001'), (3, 'PARIS', NULL), (4, 'PARIS', NULL)"))
        with engine.connect() as connection:
            with pytest.raises(DuplicateRowsError) as caught:
                add_missing_schema(connection, Base.metadata)
            message = str(caught.value)
            assert "ref_cities (name, zip_code), contrainte uq_ref_cities_name_zip_code : 2 lignes identiques, id 1, 2" in message
            assert "PARIS" not in message and "Lyon" not in message and "id 3" not in message
            connection.rollback()
            assert "uq_ref_cities_name_zip_code" not in {i["name"] for i in inspect(connection).get_indexes("ref_cities")}
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM ref_cities WHERE id = 2"))
            done = add_missing_schema(connection, Base.metadata)
            assert "contrainte d'unicité uq_ref_cities_name_zip_code" in done
            assert "contrainte d'unicité uq_teachers_identity" in done
        with engine.begin() as connection:
            assert not [item for item in missing_schema(connection, Base.metadata) if "unicité" in item]
            assert not [item for item in add_missing_schema(connection, Base.metadata) if "unicité" in item]
        # L'index créé tient la règle, et sa violation est reconnue comme celle de la contrainte.
        with sessionmaker(bind=engine)() as db:
            with pytest.raises(UniqueViolationError, match=CITY_MESSAGE):
                _city(db, "Lyon", "69001")

    def test_postgresql_missing_constraint_is_created_and_named(self, postgres_engine):
        with postgres_engine.begin() as connection:
            connection.execute(text('ALTER TABLE ref_cities DROP CONSTRAINT "uq_ref_cities_name_zip_code"'))
            assert "contrainte d'unicité uq_ref_cities_name_zip_code" in missing_schema(connection, Base.metadata)
            connection.execute(text("INSERT INTO ref_cities (name, zip_code) VALUES ('Lyon', '69001'), ('Lyon', '69001')"))
            first, second = connection.execute(text("SELECT id FROM ref_cities ORDER BY id")).scalars().all()
        with postgres_engine.connect() as connection:
            with pytest.raises(DuplicateRowsError, match=f"2 lignes identiques, id {first}, {second}"):
                add_missing_schema(connection, Base.metadata)
            connection.rollback()
        with postgres_engine.begin() as connection:
            connection.execute(text("DELETE FROM ref_cities WHERE id = :id"), {"id": second})
            assert "contrainte d'unicité uq_ref_cities_name_zip_code" in add_missing_schema(connection, Base.metadata)
            assert not [item for item in missing_schema(connection, Base.metadata) if "unicité" in item]
        with sessionmaker(bind=postgres_engine)() as db:
            with pytest.raises(UniqueViolationError, match=CITY_MESSAGE) as caught:
                _city(db, "Lyon", "69001")
            assert caught.value.details["constraint"] == "uq_ref_cities_name_zip_code"

    def test_existing_constraints_are_recognised_by_name_or_columns(self, sqlite_file_engine):
        """Une base neuve a des contraintes de table, une base mise à niveau des index uniques ; une
        contrainte du même contenu sous un autre nom compte aussi : rien n'est créé deux fois."""
        engine = sqlite_file_engine
        with engine.begin() as connection:
            assert not [item for item in missing_schema(connection, Base.metadata) if "unicité" in item]
        drop_sqlite_unique_constraint(engine, "ref_cities", "uq_ref_cities_name_zip_code")
        with engine.begin() as connection:
            connection.execute(text('CREATE UNIQUE INDEX "old_city_index" ON ref_cities (name, zip_code)'))
            assert not [item for item in missing_schema(connection, Base.metadata) if "unicité" in item]
