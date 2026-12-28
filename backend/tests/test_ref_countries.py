"""
Nomenclature des pays livrée par base_school (`data/ref_countries.json`, ISO 3166-1) : contenu du
fichier, rapprochement des libellés SIECLE, et migration 1.8.0 qui donne leur code aux pays déjà
présents avant le chargement du fichier — sans doublon « FRANCE » / « France ».
"""
import importlib
import json
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app.core.modules.data import load_data
from backend.app.core.modules.manifest import read_manifest
from backend.app.modules.base_school.models.ref_country import normalize_country_name

MODULE_DIR = Path(__file__).resolve().parents[1] / "app" / "modules" / "base_school"
migration = importlib.import_module("backend.app.modules.base_school.migrations.v1_8_0.pre_ref_countries_codes")


def test_data_file_is_the_iso_list():
    document = json.loads((MODULE_DIR / "data" / "ref_countries.json").read_text(encoding="utf-8"))
    assert document["model"] == "ref_countries" and document["key"] == "code" and document["update"] is True
    codes = [record["code"] for record in document["records"]]
    names = [record["name"] for record in document["records"]]
    assert len(codes) == len(set(codes)) == 249
    assert all(len(code) == 2 and code.isupper() for code in codes)
    assert len(names) == len(set(names))
    assert {"FR": "France", "DE": "Allemagne", "CI": "Côte d’Ivoire"}.items() <= dict(zip(codes, names)).items()


def test_siecle_labels_match_the_delivered_names():
    assert normalize_country_name("FRANCE") == normalize_country_name("France")
    assert normalize_country_name("COTE D'IVOIRE") == normalize_country_name("Côte d’Ivoire")
    assert normalize_country_name("ETATS-UNIS") == normalize_country_name("États-Unis")
    assert normalize_country_name("  ") == ""


def test_migration_then_data_load_on_an_old_database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE ref_countries (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE, external_id VARCHAR(255))"))
        connection.execute(text("INSERT INTO ref_countries (id, name) VALUES (1, 'FRANCE'), (2, 'Atlantide'), (3, 'ROYAUME-UNI')"))
    with Session(engine) as db:
        migration.migrate(db, None)
        load_data(db, read_manifest(MODULE_DIR), only_updatable=True)
        db.commit()
    with engine.connect() as connection:
        rows = {row.id: (row.code, row.name) for row in connection.execute(text("SELECT id, code, name FROM ref_countries"))}
    # Les pays reconnus gardent leur ligne (et donc les fiches qui la désignent) et prennent le nom livré.
    assert rows[1] == ("FR", "France")
    assert rows[3] == ("GB", "Royaume-Uni")
    # Un pays inconnu de la nomenclature reste, sans code.
    assert rows[2] == (None, "Atlantide")
    assert len(rows) == 249 + 1
    # Un second passage ne change rien.
    with Session(engine) as db:
        migration.migrate(db, None)
        load_data(db, read_manifest(MODULE_DIR), only_updatable=True)
        db.commit()
    with engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM ref_countries")).scalar() == 250


def test_exact_name_wins_when_two_spellings_coexist(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE ref_countries (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL UNIQUE, external_id VARCHAR(255))"))
        connection.execute(text("INSERT INTO ref_countries (id, name) VALUES (1, 'FRANCE'), (2, 'France')"))
    with Session(engine) as db:
        migration.migrate(db, None)
        load_data(db, read_manifest(MODULE_DIR), only_updatable=True)
        db.commit()
    with engine.connect() as connection:
        rows = {row.id: (row.code, row.name) for row in connection.execute(text("SELECT id, code, name FROM ref_countries"))}
    assert rows[2] == ("FR", "France") and rows[1] == (None, "FRANCE")


def test_find_by_name_matches_a_siecle_label():
    from sqlalchemy.orm import sessionmaker
    from backend.app.core.models.base import Base
    from backend.app.modules.base_school.models.ref_country import RefCountry
    from backend.tests.db_test_utils import make_test_engine

    engine = make_test_engine()
    Base.metadata.create_all(bind=engine)
    db_session = sessionmaker(bind=engine)()
    country = RefCountry.create(db_session, {"name": "Pays d’Essai"})
    assert RefCountry.find_by_name(db_session, "PAYS D'ESSAI").id == country.id
    assert RefCountry.find_by_name(db_session, "Pays d’Essai").id == country.id
    assert RefCountry.find_by_name(db_session, "PAYS INCONNU") is None
    assert RefCountry.find_by_name(db_session, "") is None
