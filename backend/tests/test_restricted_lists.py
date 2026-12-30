"""
Toutes les listes génériques s'ouvrent pour un utilisateur restreint — audit d'architecture du
2026-12-29, BACK-5 (architecture.md § 18.M, « Coût d'une liste »).

Le préchargement des lectures système (`system_mode.prefetch_for_serialization`) appelait
`selectinload` sur le chemin de chaque champ lié, y compris quand ce chemin est une propriété
Python et non une relation de l'ORM (`constraint_record` de Teacher et Division) : `ArgumentError`,
donc une erreur 500 des listes Professeurs et Classes pour les groupes « Consultation » et
« Gestionnaire », les seuls dont une lecture est filtrée (portée « les miens ou partagés » des
filtres enregistrés).

Le test ouvre CHAQUE route de liste de `MODEL_MAP`, avec des données dans les deux listes en cause,
pour un membre de chacun des deux groupes du socle. Une liste refusée (403) est un résultat
légitime ; une erreur 500, jamais.
"""
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.generic import MODEL_MAP
from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import ResGroup, SystemSetting, User
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.mef import Mef, MefDivision
from backend.app.modules.base_school.models.ref_grade import RefGrade
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.student import Student
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.core.models.base import Base
from backend.app.core.modules.security import CONSULTATION, GESTIONNAIRE, sync_rights
from backend.app.core.system_mode import is_restricted
from backend.app.main import app
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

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
        sync_rights(session)
        session.commit()
        yield session
    finally:
        session.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


def _member_of(db, group_name: str) -> int:
    user = User.create(db, {"first_name": "Compte", "last_name": group_name, "email": None})
    group = db.query(ResGroup).filter(ResGroup.name == group_name).one()
    group.update(db, {"user_ids": [user.id]})
    db.commit()
    return user.id


def _seed(db) -> None:
    """Données en mode système : au moins une ligne dans les listes qui préchargeaient une
    propriété (professeurs, classes), et quelques autres."""
    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {
        "school_id": school.id, "code_national": "MEF_6", "name": "6e", "ref_grade_id": grade.id,
        "max_students_per_class": 30, "forecast_student_count": 60,
    })
    division = Division.create(db, {"code": "6A", "name": "6e A", "school_id": school.id})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": school.id})
    Student.create(db, {"first_name": "Arthur", "last_name": "MOREAU", "mef_id": mef.id, "division_id": division.id})
    db.commit()


@pytest.mark.parametrize("group_name", [CONSULTATION, GESTIONNAIRE])
def test_every_generic_list_opens_for_a_restricted_user(db, group_name):
    _seed(db)
    _ACTING["user_id"] = _member_of(db, group_name)

    # Le cas couvert est bien celui d'un utilisateur restreint (sinon le préchargement ne s'exécute
    # pas et le test ne prouverait rien).
    db.skolastix_user_id = _ACTING["user_id"]
    assert is_restricted(db)
    db.skolastix_user_id = None

    client = TestClient(app, raise_server_exceptions=False)
    failures = {}
    for resource_name in MODEL_MAP:
        response = client.get(f"/api/generic/{resource_name}?limit=50")
        if response.status_code >= 500:
            failures[resource_name] = response.text[:200]
    assert failures == {}

    for resource_name in ("teachers", "divisions"):
        response = client.get(f"/api/generic/{resource_name}")
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 1


def test_list_limit_is_capped(db):
    """BACK-4 : une page de plus de 1 000 lignes est refusée (422), 1 000 est accepté."""
    client = TestClient(app)
    assert client.get("/api/generic/teachers?limit=1000").status_code == 200
    assert client.get("/api/generic/teachers?limit=1001").status_code == 422
    assert client.get("/api/generic/teachers?limit=100000").status_code == 422
