"""
Lignes d'une liste intégrée (one2many possédé) renvoyées par une fiche avec leurs champs d'audit
(`create_date`, `write_date`, `create_user_id`, `write_user_id`), tels que la lecture les donne : ils
sont écartés, comme au premier niveau (2026-12-31 — sinon « Erreur interne du serveur » à
l'enregistrement de la fenêtre « Détail » d'un service, à cause de ses répartitions).
"""
import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.tests.db_test_utils import make_test_engine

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


def test_les_champs_d_audit_d_une_ligne_renvoyee_sont_ecartes(db):
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School

    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF_TEST", "name": "MEF", "ref_grade_id": grade.id})
    division = Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id,
                                    "mef_link_ids": [{"mef_id": mef.id, "forecast_student_count": 20}]})
    db.commit()
    link = division.mef_links[0]
    created = link.create_date

    division.update(db, {"mef_link_ids": [{
        "id": link.id, "mef_id": mef.id, "forecast_student_count": 22,
        "create_date": "2026-12-31T15:38:12.322125", "write_date": "2026-12-31T15:38:12.322125",
        "create_user_id": 999, "write_user_id": 999,
    }]})
    db.commit()

    assert link.forecast_student_count == 22
    assert link.create_date == created and link.create_user_id != 999
