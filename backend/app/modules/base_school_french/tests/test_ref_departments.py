"""
Départements et académie d'un établissement (spec.md, cas particulier `RefDepartement`) : fichiers
livrés, département calculé sur la ville (code INSEE, à défaut code postal, pour une ville de France),
France par défaut, académie de l'établissement lue sur sa ville, reprise des villes existantes.
"""
import json
import pathlib

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.base import Base
from backend.app.core.modules.data import load_data
from backend.app.core.modules.manifest import read_manifest
from backend.app.modules.base_school.models.ref_city import RefCity
from backend.app.modules.base_school.models.ref_country import RefCountry
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school_french.models.ref_academie import RefAcademie
from backend.app.modules.base_school_french.models.ref_department import (
    RefDepartement,
    department_code_from_insee,
    department_code_from_zip,
)
from backend.tests.db_test_utils import make_test_engine

MODULE_DIR = pathlib.Path(__file__).resolve().parents[1]
BASE_SCHOOL_DIR = MODULE_DIR.parent / "base_school"

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _records(name: str) -> list[dict]:
    return json.loads((MODULE_DIR / "data" / name).read_text(encoding="utf-8"))["records"]


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        load_data(db, read_manifest(BASE_SCHOOL_DIR))
        load_data(db, read_manifest(MODULE_DIR))
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _department(db, code: str) -> int:
    return db.query(RefDepartement).filter(RefDepartement.code == code).one().id


class TestDeliveredFiles:
    def test_every_department_belongs_to_a_delivered_academy(self):
        departments = _records("ref_departments.json")
        academies = {record["code"] for record in _records("ref_academies.json")}
        codes = [record["code"] for record in departments]
        assert len(codes) == len(set(codes)) == 107
        assert {"01", "2A", "2B", "95", "971", "976", "977", "978", "988"} <= set(codes)
        assert {record["academie_id"]["key"] for record in departments} == academies
        by_code = {record["code"]: record["academie_id"]["key"] for record in departments}
        assert (by_code["93"], by_code["92"], by_code["75"], by_code["978"]) == ("24", "25", "01", "32")

    def test_delivered_cities_are_the_ones_the_zip_code_misleads(self):
        for record in _records("ref_cities.json"):
            department = record["department_id"]["key"]
            assert department_code_from_insee(record["insee_code"]) == department
            assert department_code_from_zip(record["zip_code"]) != department, record["name"]


class TestDepartmentCodes:
    @pytest.mark.parametrize("insee, expected", [("75056", "75"), ("2A004", "2A"), ("97411", "974"), ("98818", "988"), ("", None), (None, None)])
    def test_from_insee(self, insee, expected):
        assert department_code_from_insee(insee) == expected

    @pytest.mark.parametrize("zip_code, expected", [("75016", "75"), ("01200", "01"), ("20000", "2A"), ("20200", "2B"), ("97400", "974"), ("7501", None), ("CEDEX", None)])
    def test_from_zip(self, zip_code, expected):
        assert department_code_from_zip(zip_code) == expected


class TestCityDepartment:
    def test_new_city_is_french_by_default(self, db_session):
        city = RefCity.create(db_session, {"name": "PARIS", "zip_code": "75016"})
        assert db_session.get(RefCountry, city.country_id).code == "FR"
        assert city.department_id == _department(db_session, "75")
        defaults = RefCity.default_get(db_session, {})
        assert defaults["country_id"] == city.country_id

    def test_insee_code_wins_over_zip_code(self, db_session):
        city = RefCity.create(db_session, {"name": "ÉLOISE", "zip_code": "01200", "insee_code": "74109"})
        assert city.department_id == _department(db_session, "74")

    def test_only_french_cities_have_a_department(self, db_session):
        italy = db_session.query(RefCountry).filter(RefCountry.code == "IT").one()
        rome = RefCity.create(db_session, {"name": "Rome", "zip_code": "00118", "country_id": italy.id})
        nowhere = RefCity.create(db_session, {"name": "Quelque part", "zip_code": "75001", "country_id": None})
        assert rome.department_id is None and nowhere.department_id is None

    def test_recomputed_when_the_zip_code_changes(self, db_session):
        city = RefCity.create(db_session, {"name": "BASTIA", "zip_code": "20000"})
        assert city.department_id == _department(db_session, "2A")
        city.update(db_session, {"zip_code": "20200"})
        assert city.department_id == _department(db_session, "2B")

    def test_school_academy_is_read_on_its_city(self, db_session):
        city = RefCity.create(db_session, {"name": "MONTREUIL", "zip_code": "93100"})
        school = School.create(db_session, {"uai": "0930001A", "name": "Collège", "city_id": city.id})
        creteil = db_session.query(RefAcademie).filter(RefAcademie.code == "24").one()
        assert school.academie_id == creteil.id

    def test_import_finds_a_delivered_city_whatever_its_case(self, db_session):
        delivered = db_session.query(RefCity).filter(RefCity.name == "Saint-Martin", RefCity.zip_code == "97150").one()
        assert RefCity.find_by_name_zip(db_session, "SAINT-MARTIN", "97150").id == delivered.id
        assert delivered.department_id == _department(db_session, "978")

    def test_published_type_of_the_chained_related_field(self):
        assert School.academie_id.target_column(School) is RefDepartement.__table__.c.academie_id


class TestExistingCities:
    def test_complete_french_cities(self, db_session):
        from backend.app.modules.base_school_french.hooks import complete_french_cities
        connection = db_session.connection()
        connection.execute(text("INSERT INTO ref_cities (name, zip_code) VALUES ('LYON', '69003')"))
        complete_french_cities(db_session)
        complete_french_cities(db_session)  # un second passage ne change rien
        lyon = db_session.query(RefCity).filter(RefCity.name == "LYON").one()
        assert db_session.get(RefCountry, lyon.country_id).code == "FR"
        assert lyon.department_id == _department(db_session, "69")

    def test_data_reload_keeps_one_row_per_city(self, db_session):
        count = db_session.query(RefCity).count()
        load_data(db_session, read_manifest(MODULE_DIR), only_updatable=True)
        assert db_session.query(RefCity).count() == count == len(_records("ref_cities.json"))
