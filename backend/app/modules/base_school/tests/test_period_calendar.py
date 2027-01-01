"""
Calendrier des périodes (audit d'architecture GEN-6 point 1 ; spec.md « Périodes » ; architecture.md
§ 10.E) : règles portées au serveur, enregistrement du calendrier en une transaction, code unique
par type et par établissement.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import Base
from backend.app.core.models.unique import UniqueViolationError
from backend.app.main import app
from backend.app.modules.base_school.models.period import Period, period_calendar_batch
from backend.app.modules.base_school.models.period_type import PeriodType
from backend.app.modules.base_school.models.school import School
from backend.tests.db_test_utils import drop_sqlite_unique_constraint, make_admin_user_override, make_test_engine

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

RENTREE = date(2026, 9, 2)
SORTIE = date(2027, 7, 4)


def _school(db, name="Collège", uai="0750001A", start=RENTREE, end=SORTIE):
    vals = {"name": name, "student_start_date": start, "student_end_date": end}
    if "uai" in School.__table__.columns:  # module base_school_french : code UAI obligatoire
        vals["uai"] = uai
    return School.create(db, vals)


def _period(db, period_type, school, code, start, end):
    return Period.create(db, {"period_type_id": period_type.id, "school_id": school.id, "code": code,
                              "name": code, "start_date": start, "end_date": end})


def _calendar(db, period_type, school):
    return [(p.code, p.start_date, p.end_date) for p in db.query(Period).filter(
        Period.period_type_id == period_type.id, Period.school_id == school.id).order_by(Period.start_date)]


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


class TestCodeUniquePerCalendar:
    """Le « bogue probable » de l'audit, vérifié par un essai sur une copie de la base de
    démonstration avant correction (IntegrityError « UNIQUE constraint failed: periods.code ») : le
    code était unique dans toute la base, alors que l'écran propose P1, P2… pour chaque calendrier."""

    def test_same_code_for_two_schools_and_two_types(self, db_session):
        college, lycee = _school(db_session), _school(db_session, "Lycée", "0750002B")
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        trimestre = PeriodType.create(db_session, {"name": "Trimestre"})
        for period_type in (semestre, trimestre):
            for school in (college, lycee):
                _period(db_session, period_type, school, "P1", RENTREE, SORTIE)
        db_session.commit()
        assert db_session.query(Period).filter(Period.code == "P1").count() == 4

    def test_same_code_twice_in_one_calendar_is_refused(self, db_session):
        school = _school(db_session, start=None, end=None)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        _period(db_session, semestre, school, "P1", date(2026, 9, 1), date(2027, 1, 31))
        with pytest.raises(UniqueViolationError, match="Une période de ce calendrier porte déjà ce code."):
            _period(db_session, semestre, school, "P1", date(2027, 2, 1), date(2027, 6, 30))


class TestContinuityRule:
    def test_a_whole_year_period_is_accepted(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        _period(db_session, semestre, school, "A", RENTREE, SORTIE)

    def test_overlap_is_refused(self, db_session):
        school = _school(db_session, start=None, end=None)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        _period(db_session, semestre, school, "S1", date(2026, 9, 1), date(2027, 1, 31))
        with pytest.raises(ValueError, match="se chevauchent"):
            _period(db_session, semestre, school, "S2", date(2027, 1, 15), date(2027, 6, 30))

    def test_gap_is_refused(self, db_session):
        school = _school(db_session, start=None, end=None)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        _period(db_session, semestre, school, "S1", date(2026, 9, 1), date(2027, 1, 31))
        with pytest.raises(ValueError, match="Trou"):
            _period(db_session, semestre, school, "S2", date(2027, 2, 3), date(2027, 6, 30))

    def test_end_before_start_is_refused(self, db_session):
        school = _school(db_session, start=None, end=None)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        with pytest.raises(ValueError, match="avant de commencer"):
            _period(db_session, semestre, school, "S1", date(2027, 1, 31), date(2026, 9, 1))

    def test_contiguous_periods_without_school_dates_are_accepted_one_by_one(self, db_session):
        school = _school(db_session, start=None, end=None)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        _period(db_session, semestre, school, "S1", date(2026, 9, 1), date(2027, 1, 31))
        _period(db_session, semestre, school, "S2", date(2027, 2, 1), date(2027, 6, 30))

    @pytest.mark.parametrize("start, end, message", [
        (date(2026, 9, 1), SORTIE, "rentrée"),
        (RENTREE, date(2027, 6, 30), "sortie"),
    ])
    def test_calendar_runs_from_start_to_end_of_school_year(self, db_session, start, end, message):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        with pytest.raises(ValueError, match=message):
            _period(db_session, semestre, school, "S1", start, end)

    def test_calendars_of_other_types_and_schools_are_independent(self, db_session):
        college, lycee = _school(db_session), _school(db_session, "Lycée", "0750002B")
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        trimestre = PeriodType.create(db_session, {"name": "Trimestre"})
        _period(db_session, semestre, college, "S", RENTREE, SORTIE)
        _period(db_session, trimestre, college, "T", RENTREE, SORTIE)
        _period(db_session, semestre, lycee, "S", RENTREE, SORTIE)

    def test_moving_a_date_alone_is_refused(self, db_session):
        """Couper une période en deux est deux écritures : ligne à ligne, la première laisse un
        trou. C'est le rôle de `set_calendar`."""
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        period = _period(db_session, semestre, school, "S1", RENTREE, SORTIE)
        with pytest.raises(ValueError, match="sortie"):
            period.update(db_session, {"end_date": date(2027, 1, 31)})

    def test_renaming_a_period_is_free(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        period = _period(db_session, semestre, school, "S1", RENTREE, SORTIE)
        period.update(db_session, {"code": "ANNEE", "name": "Année", "start_date": RENTREE, "end_date": SORTIE})
        assert period.code == "ANNEE"


class TestDelete:
    def _two_semesters(self, db):
        school = _school(db)
        semestre = PeriodType.create(db, {"name": "Semestre"})
        with period_calendar_batch(db):
            s1 = _period(db, semestre, school, "S1", RENTREE, date(2027, 1, 31))
            s2 = _period(db, semestre, school, "S2", date(2027, 2, 1), SORTIE)
        return school, semestre, s1, s2

    def test_deleting_a_period_that_leaves_a_hole_is_refused(self, db_session):
        _, _, s1, _ = self._two_semesters(db_session)
        with pytest.raises(ValueError, match="rentrée"):
            s1.delete(db_session)

    def test_deleting_the_last_period_of_a_calendar_is_allowed(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        period = _period(db_session, semestre, school, "A", RENTREE, SORTIE)
        period.delete(db_session)
        assert db_session.query(Period).count() == 0

    def test_deleting_the_school_or_the_type_deletes_the_calendar(self, db_session):
        school, semestre, _, _ = self._two_semesters(db_session)
        semestre.delete(db_session)
        assert db_session.query(Period).count() == 0
        other_type = PeriodType.create(db_session, {"name": "Trimestre"})
        with period_calendar_batch(db_session):
            _period(db_session, other_type, school, "T1", RENTREE, date(2026, 12, 31))
            _period(db_session, other_type, school, "T2", date(2027, 1, 1), SORTIE)
        school.delete(db_session)
        assert db_session.query(Period).count() == 0


class TestSetCalendar:
    def _setup(self, db):
        school = _school(db)
        semestre = PeriodType.create(db, {"name": "Semestre"})
        year = _period(db, semestre, school, "P1", RENTREE, SORTIE)
        return school, semestre, year

    def test_split_in_three_in_one_call(self, db_session):
        school, semestre, year = self._setup(db_session)
        result = semestre.set_calendar(db_session, school.id, [
            {"id": year.id, "code": "T1", "name": "Trimestre 1", "start_date": "2026-09-02", "end_date": "2026-11-30"},
            {"code": "T2", "name": "Trimestre 2", "start_date": "2026-12-01", "end_date": "2027-02-28"},
            {"code": "T3", "name": "Trimestre 3", "start_date": "2027-03-01", "end_date": "2027-07-04"},
        ])
        assert result["period_ids"][0] == year.id and len(result["period_ids"]) == 3
        assert _calendar(db_session, semestre, school) == [
            ("T1", RENTREE, date(2026, 11, 30)), ("T2", date(2026, 12, 1), date(2027, 2, 28)),
            ("T3", date(2027, 3, 1), SORTIE),
        ]

    def test_omitted_periods_are_deleted_and_codes_can_be_swapped(self, db_session):
        school, semestre, year = self._setup(db_session)
        ids = semestre.set_calendar(db_session, school.id, [
            {"id": year.id, "code": "P1", "name": "1", "start_date": "2026-09-02", "end_date": "2026-12-31"},
            {"code": "P2", "name": "2", "start_date": "2027-01-01", "end_date": "2027-03-31"},
            {"code": "P3", "name": "3", "start_date": "2027-04-01", "end_date": "2027-07-04"},
        ])["period_ids"]
        semestre.set_calendar(db_session, school.id, [
            {"id": ids[0], "code": "P2", "name": "1", "start_date": "2026-09-02", "end_date": "2026-12-31"},
            {"id": ids[1], "code": "P1", "name": "2", "start_date": "2027-01-01", "end_date": "2027-07-04"},
        ])
        assert _calendar(db_session, semestre, school) == [
            ("P2", RENTREE, date(2026, 12, 31)), ("P1", date(2027, 1, 1), SORTIE),
        ]
        assert db_session.get(Period, ids[2]) is None

    def test_an_invalid_calendar_is_refused(self, db_session):
        school, semestre, year = self._setup(db_session)
        with pytest.raises(ValueError, match="Trou"):
            semestre.set_calendar(db_session, school.id, [
                {"id": year.id, "code": "S1", "name": "S1", "start_date": "2026-09-02", "end_date": "2027-01-31"},
                {"code": "S2", "name": "S2", "start_date": "2027-02-05", "end_date": "2027-07-04"},
            ])

    @pytest.mark.parametrize("rows, message", [
        ([{"code": "S1", "name": "", "start_date": "2026-09-02", "end_date": "2027-07-04"}], "code et un nom"),
        ([{"code": "S1", "name": "S1", "start_date": "pas une date", "end_date": "2027-07-04"}], "Dates invalides"),
        ([{"code": "S1", "name": "a", "start_date": "2026-09-02", "end_date": "2026-12-31"},
          {"code": "S1", "name": "b", "start_date": "2027-01-01", "end_date": "2027-07-04"}], "même code"),
        ([{"id": 999, "code": "S1", "name": "a", "start_date": "2026-09-02", "end_date": "2027-07-04"}], "introuvable"),
    ])
    def test_bad_rows_are_refused_with_a_clear_message(self, db_session, rows, message):
        school, semestre, _ = self._setup(db_session)
        with pytest.raises(ValueError, match=message):
            semestre.set_calendar(db_session, school.id, rows)


class TestSchoolDatesMoveTheCalendar:
    def test_first_and_last_periods_follow_the_school_dates(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        semestre.set_calendar(db_session, school.id, [
            {"code": "S1", "name": "S1", "start_date": "2026-09-02", "end_date": "2027-01-31"},
            {"code": "S2", "name": "S2", "start_date": "2027-02-01", "end_date": "2027-07-04"},
        ])
        school.update(db_session, {"student_start_date": date(2026, 9, 1), "student_end_date": date(2027, 7, 3)})
        assert _calendar(db_session, semestre, school) == [
            ("S1", date(2026, 9, 1), date(2027, 1, 31)), ("S2", date(2027, 2, 1), date(2027, 7, 3)),
        ]

    def test_a_move_that_would_empty_a_period_is_refused(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        semestre.set_calendar(db_session, school.id, [
            {"code": "S1", "name": "S1", "start_date": "2026-09-02", "end_date": "2027-01-31"},
            {"code": "S2", "name": "S2", "start_date": "2027-02-01", "end_date": "2027-07-04"},
        ])
        with pytest.raises(ValueError, match="avant de commencer"):
            school.update(db_session, {"student_end_date": date(2027, 1, 15)})

    def test_saving_the_school_without_moving_its_dates_ignores_an_old_calendar(self, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        with period_calendar_batch(db_session):  # calendrier d'avant la règle : troué
            _period(db_session, semestre, school, "S1", RENTREE, date(2027, 1, 15))
            _period(db_session, semestre, school, "S2", date(2027, 2, 1), SORTIE)
        school.update(db_session, {"name": "Collège rebaptisé", "student_start_date": RENTREE, "student_end_date": SORTIE})
        assert school.name == "Collège rebaptisé"


class TestThroughTheApi:
    """Par la route générique d'appel de méthode : une seule transaction, annulée en bloc."""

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

    def test_a_refused_calendar_leaves_nothing_half_saved(self, client, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        year = _period(db_session, semestre, school, "P1", RENTREE, SORTIE)
        db_session.commit()
        response = client.post(f"/api/generic/period_types/{semestre.id}/call/set_calendar", json={"kwargs": {
            "school_id": school.id,
            "periods": [
                {"id": year.id, "code": "S1", "name": "S1", "start_date": "2026-09-02", "end_date": "2027-01-31"},
                {"code": "S2", "name": "S2", "start_date": "2027-02-05", "end_date": "2027-07-04"},
            ],
        }})
        assert response.status_code == 400
        assert "Trou" in response.json()["detail"]
        db_session.expire_all()
        assert _calendar(db_session, semestre, school) == [("P1", RENTREE, SORTIE)]

    def test_a_valid_calendar_is_saved(self, client, db_session):
        school = _school(db_session)
        semestre = PeriodType.create(db_session, {"name": "Semestre"})
        db_session.commit()
        response = client.post(f"/api/generic/period_types/{semestre.id}/call/set_calendar", json={"kwargs": {
            "school_id": school.id,
            "periods": [
                {"code": "S1", "name": "S1", "start_date": "2026-09-02", "end_date": "2027-01-31"},
                {"code": "S2", "name": "S2", "start_date": "2027-02-01", "end_date": "2027-07-04"},
            ],
        }})
        assert response.status_code == 200, response.text
        db_session.expire_all()
        assert [code for code, _s, _e in _calendar(db_session, semestre, school)] == ["S1", "S2"]


class TestMigration:
    """base_school 1.12.0 : l'index unique `ix_periods_code` d'une base existante est retiré, puis
    l'ajout automatique du schéma crée l'index ordinaire et l'index unique par calendrier."""

    def test_existing_database_is_migrated_and_replay_does_nothing(self, tmp_path):
        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import add_missing_schema, missing_schema
        from backend.app.modules.base_school.migrations.v1_12_0 import pre_period_code_unique_per_calendar as migration

        engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
        Base.metadata.create_all(bind=engine)
        # État d'avant 1.12.0 : ni la règle par calendrier (contrainte de table d'une base neuve depuis
        # l'unicité déclarative, GEN-6 point 2), ni l'index ordinaire, mais l'index unique sur le code.
        drop_sqlite_unique_constraint(engine, "periods", "uq_periods_type_school_code")
        with engine.begin() as connection:
            connection.execute(text('DROP INDEX "ix_periods_code"'))
            connection.execute(text('CREATE UNIQUE INDEX "ix_periods_code" ON "periods" ("code")'))
        with sqlite_foreign_keys_suspended(engine) as connection:
            db = sessionmaker()(bind=connection)
            migration.migrate(db, "1.11.0")
            add_missing_schema(connection, Base.metadata)
            indexes = {index["name"]: bool(index["unique"]) for index in inspect(connection).get_indexes("periods")}
            assert indexes["ix_periods_code"] is False
            assert indexes["uq_periods_type_school_code"] is True
            migration.migrate(db, "1.11.0")
            assert [item for item in missing_schema(connection, Base.metadata) if "periods" in item] == []
            db.commit()
        engine.dispose()
