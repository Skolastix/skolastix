"""
Ordre de tri des enregistrements (architecture.md § 15.AQ) : `__default_order__` d'un modèle, à la
façon du `_order` d'Odoo, et paramètre `order` de la liste générique qui le remplace le temps d'une
requête. Le texte se trie sans tenir compte des accents ni de la casse, les vides en dernier, l'id
départageant toujours.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import Base
from backend.app.core.modules import all_models
from backend.app.main import app
from backend.app.modules.base_school.models.ref_country import RefCountry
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


def _countries(db: Session, *rows: tuple[str, str | None]) -> None:
    """Pays créés DANS CET ORDRE : l'id suit l'ordre d'insertion, pas l'ordre alphabétique."""
    for name, code in rows:
        country = RefCountry(name=name, code=code)
        country._via_crud_mixin_create = True
        db.add(country)
        db.flush()
    db.commit()


def _names(records) -> list[str]:
    return [record.name for record in records]


def test_countries_follow_their_name_whatever_their_id(db_session):
    # L'Italie créée la première (petit id), comme dans une base qui avait des pays avant la
    # liste ISO : elle ne doit pas pour autant rester en tête.
    _countries(db_session, ("Italie", "IT"), ("Zimbabwe", "ZW"), ("Espagne", "ES"), ("Égypte", "EG"), ("eswatini", None), ("Îles Åland", "AX"))
    assert _names(RefCountry.read(db_session)) == ["Égypte", "Espagne", "eswatini", "Îles Åland", "Italie", "Zimbabwe"]


def test_a_requested_order_replaces_the_model_one(db_session):
    _countries(db_session, ("Italie", "IT"), ("Égypte", "EG"), ("Zimbabwe", "ZW"))
    assert _names(RefCountry.read(db_session, order="name desc")) == ["Zimbabwe", "Italie", "Égypte"]
    assert _names(RefCountry.read(db_session, order="id")) == ["Italie", "Égypte", "Zimbabwe"]


def test_empty_values_come_last_in_both_directions(db_session):
    _countries(db_session, ("Atlantide", None), ("Italie", "IT"), ("Égypte", "EG"))
    assert _names(RefCountry.read(db_session, order="code")) == ["Égypte", "Italie", "Atlantide"]
    assert _names(RefCountry.read(db_session, order="code desc")) == ["Italie", "Égypte", "Atlantide"]


def test_paging_never_skips_nor_repeats_a_row(db_session):
    # Tous les codes vides : seul l'id départage, et la pagination doit rester stable.
    _countries(db_session, *[(f"Pays {index:02d}", None) for index in range(7)])
    pages = [RefCountry.read(db_session, order="code", limit=3, offset=offset) for offset in (0, 3, 6)]
    assert [record.id for page in pages for record in page] == sorted(record.id for record in RefCountry.read(db_session))


@pytest.mark.parametrize("order", ["nom", "name sideways", "name desc extra", "name,,id", "academie_id.name"])
def test_a_bad_order_is_refused(order):
    with pytest.raises(ValueError):
        RefCountry.parse_order(order)


def test_every_model_default_order_is_valid():
    """Une faute de frappe dans un `__default_order__` casserait chaque lecture du modèle."""
    for tablename, model in all_models().items():
        order = getattr(model, "__default_order__", None)
        if order is None:
            continue
        assert isinstance(order, str), f"{tablename} : __default_order__ s'écrit en texte, à la façon d'Odoo"
        assert model.parse_order(order), tablename


def test_list_endpoint_uses_the_model_order_then_the_requested_one(db_session):
    _countries(db_session, ("Italie", "IT"), ("Égypte", "EG"), ("Zimbabwe", "ZW"))
    response = client.get("/api/generic/ref_countries")
    assert response.status_code == 200
    assert [item["name"] for item in response.json()["items"]] == ["Égypte", "Italie", "Zimbabwe"]

    response = client.get("/api/generic/ref_countries", params={"order": "name desc", "limit": 2})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [item["name"] for item in body["items"]] == ["Zimbabwe", "Italie"]


def test_list_endpoint_refuses_an_unknown_order_key(db_session):
    response = client.get("/api/generic/ref_countries", params={"order": "nom"})
    assert response.status_code == 400
    assert "nom" in response.json()["detail"]
