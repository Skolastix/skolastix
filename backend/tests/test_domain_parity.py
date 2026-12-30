"""
Un seul langage de domaines, deux évaluateurs — audit d'architecture du 2026-12-29, SEP-2 et SEP-5
(architecture.md § 5.F, « Conditions d'interface déclaratives », et § 15.AO).

Le serveur compile un domaine en SQL (`access_control.compile_domain` : droits, et demain les
listes) ; le navigateur l'évalue sur un enregistrement en mémoire (`frontend/src/utils/domain.ts` :
conditions d'un formulaire en cours de saisie, filtres des listes en attendant le mode serveur).
Les cas de `domain_parity_cases.json` sont rejoués des deux côtés — ici contre la base, et par
`frontend/src/utils/domain.parity.test.ts` contre l'évaluateur du navigateur — avec le même
résultat attendu : une divergence fait échouer l'un des deux tests.
"""
import json
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.access_control import compile_domain
from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

CASES = json.loads((Path(__file__).parent / "domain_parity_cases.json").read_text(encoding="utf-8"))

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="module")
def db():
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.subject import Subject

    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        school = School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        discipline = Discipline.create(session, {"code": "LET", "name": "Lettres"})
        subjects = [
            Subject.create(session, {"code": code, "short_name": code, "name": code, "discipline_id": discipline.id, "code_nomenclature": nomenclature})
            for code, nomenclature in (("FRANC", "020700"), ("LATIN", "021500"))
        ]
        # Les cas désignent les matières par 1 et 2 : leur ordre de création.
        by_number = {number: subject.id for number, subject in enumerate(subjects, start=1)}
        for record in CASES["records"]:
            Teacher.create(session, {
                "school_id": school.id, "first_name": "Prof", **{k: v for k, v in record.items() if k != "subject_ids"},
                "subject_ids": [by_number[number] for number in record["subject_ids"]],
            })
        session.commit()
        session.info["subject_numbers"] = {v: k for k, v in by_number.items()}
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


def _numbered(domain, numbers_to_ids):
    """Remplace les numéros de matière des cas par leurs identifiants en base (identiques sur une base
    neuve, mais sans le supposer)."""
    def value(field, raw):
        if field != "subject_ids" or isinstance(raw, bool):
            return raw
        return [numbers_to_ids[v] for v in raw] if isinstance(raw, list) else numbers_to_ids[raw]
    return [[t[0], t[1], value(t[0], t[2])] if isinstance(t, list) else t for t in domain]


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: json.dumps(case["domain"], ensure_ascii=False))
def test_server_evaluator_matches_the_shared_expectation(db, case):
    numbers_to_ids = {number: subject_id for subject_id, number in db.info["subject_numbers"].items()}
    clause = compile_domain(Teacher, json.dumps(_numbered(case["domain"], numbers_to_ids)), None)
    codes = sorted(code for (code,) in db.query(Teacher.code).filter(clause).all())
    assert codes == sorted(case["expected"])
