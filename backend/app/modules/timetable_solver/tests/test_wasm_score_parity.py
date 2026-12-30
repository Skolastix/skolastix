"""
Parité du score entre le serveur et le navigateur (audit d'architecture BACK-1 ; architecture.md
§ 26.I) : en mode client, le badge de la grille est calculé par le binaire WASM, dans le Worker de la
heatmap, sur le problème de `GET /api/solver/COURSE_PLACEMENT/problem` et les déplacements confirmés
depuis (surcharges). Ce test exécute ce binaire sous Node (`wasm_score_harness.mjs`) et compare son
score à celui de `GET /api/timetable/score` (`_explain_timetable_score_solverforge`) :

- sur l'emploi du temps tel qu'enregistré ;
- après un déplacement, déclaré en surcharge côté navigateur et réellement enregistré côté serveur
  — ce qui vérifie aussi que la place surchargée devient la place « d'origine », comme sur le
  serveur (`heatmap::apply_overrides`, règle « Minimize timetable disruption »).

Le tri et le filtrage des règles faits par le navigateur (`scoreDetail.ts::timetableScoreFromDetail`)
sont reproduits ici pour comparer `matches` clé par clé, dans l'ordre.

Ignoré sans Node ou sans le binaire WASM compilé (`build_solverforge.sh --wasm`, ignoré par git).
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.course import Course, CourseWeekType
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.timetable_base.models.preference import ResourcePreference
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.tests.db_test_utils import make_test_engine

REPO = Path(__file__).resolve().parents[5]
PKG_DIR = REPO / "frontend" / "src" / "modules" / "timetable_solver" / "wasm-solver" / "pkg"
HARNESS = Path(__file__).with_name("wasm_score_harness.mjs")
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(
    NODE is None or not (PKG_DIR / "klepsydrix_solver_wasm_bg.wasm").exists(),
    reason="Node ou binaire WASM absent (build_solverforge.sh --wasm)",
)

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        School.create(db, {"uai": "1234567A", "name": "Lycée Test"})
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        discipline = Discipline.create(db, {"code": "GEN", "name": "Général"})
        Subject.create(db, {
            "code": "MATH", "code_nomenclature": "NOM_MATH", "short_name": "Maths",
            "name": "Mathématiques", "discipline_id": discipline.id,
        })
        db.commit()
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _wasm_score(raw: dict, overrides: list) -> dict:
    result = subprocess.run(
        [NODE, str(HARNESS), str(PKG_DIR)], input=json.dumps({"raw": raw, "overrides": overrides}),
        capture_output=True, text=True, timeout=120, check=True,
    )
    return json.loads(result.stdout)


def _as_route(detail: dict) -> dict:
    """Même mise en forme que `scoreDetail.ts::timetableScoreFromDetail` (hors résumé)."""
    triggered = [c for c in detail["constraints"] if c["count"] or c["hard"] or c["medium"] or c["soft"]]
    triggered.sort(key=lambda c: (c["hard"], c["medium"], c["soft"], c["name"]))
    return {
        "hard_score": detail["hard"], "medium_score": detail["medium"], "soft_score": detail["soft"],
        "matches": {c["name"]: {"hard": c["hard"], "medium": c["medium"], "soft": c["soft"], "count": c["count"]} for c in triggered},
    }


def _server_score(db: Session) -> dict:
    from backend.app.modules.timetable_solver.models.solverforge_engine.course_placement_adapter import (
        _explain_timetable_score_solverforge,
    )
    score = _explain_timetable_score_solverforge(db, None)
    return {key: score[key] for key in ("hard_score", "medium_score", "soft_score", "matches")}


def _problem(db: Session) -> dict:
    """Ce que reçoit le navigateur : `GET /api/solver/COURSE_PLACEMENT/problem`."""
    from backend.app.modules.timetable_solver.solver_routes import _course_placement_problem
    return _course_placement_problem(db, None)


def _assert_same(local: dict, server: dict):
    assert (local["hard_score"], local["medium_score"], local["soft_score"]) == (
        server["hard_score"], server["medium_score"], server["soft_score"])
    assert list(local["matches"].items()) == list(server["matches"].items())


def test_wasm_score_equals_server_score_before_and_after_a_move(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_P1", "first_name": "Prof", "last_name": "P1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_P2", "first_name": "Prof", "last_name": "P2", "school_id": school.id})
    division = Division.create(db_session, {"code": "6A", "name": "6A", "student_count": 25, "color": "#CCCCCC", "school_id": school.id})
    room = Classroom.create(db_session, {"code": "R_P", "name": "Salle P", "school_id": school.id})
    ts1 = Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    ts2 = Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 510})
    ts3 = Timeslot.create(db_session, {"day_of_week": 2, "minutes_from_midnight": 480})
    db_session.commit()
    # Une salle inadaptée (dur) et un vœu « préféré » d'enseignant (medium).
    ResourcePreference.create(db_session, {
        "resource_type": "Classroom", "resource_id": room.id, "timeslot_id": ts1.id,
        "preference_level": "Unsuited", "week_type": "W",
    })
    ResourcePreference.create(db_session, {
        "resource_type": "Teacher", "resource_id": t2.id, "timeslot_id": ts3.id,
        "preference_level": "Preferred", "week_type": "W",
    })
    # Deux cours dans la même salle au même créneau (conflit de salle), dont un en semaine A. La
    # saisie manuelle le refuse désormais (CourseClassroomRequirement._check_room_not_double_booked,
    # audit SEP-1) : ce conflit n'existe qu'en sortie de calcul, d'où `_solver_result`.
    placed = []
    for teacher, week_type, division_ids in ((t1, "W", [division.id]), (t2, "A", [])):
        course = Course.create(db_session, {
            "subject_id": subject.id, "school_id": school.id, "duration_minutes": 30, "week_type": week_type,
            "teacher_ids": [teacher.id], "division_ids": division_ids, "timeslot_id": ts1.id,
        })
        CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": room.id, "quantity": 1, "_solver_result": True})
        placed.append(course)
    # Un cours non placé.
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 30, "teacher_ids": [t1.id]})
    db_session.commit()

    problem = _problem(db_session)
    before = _as_route(_wasm_score(problem["schedule"], []))
    _assert_same(before, _server_score(db_session))
    assert before["hard_score"] < 0  # le scénario déclenche bien des règles dures

    # Déplacement du cours de semaine A vers le mardi, semaine B : surcharge côté navigateur (le
    # problème en cache n'est pas redemandé), enregistrement réel côté serveur.
    moved = placed[1]
    index_by_id = {ts_id: idx for idx, ts_id in enumerate(problem["id_by_index"])}
    after_local = _as_route(_wasm_score(problem["schedule"], [
        {"course_id": moved.id, "timeslot_idx": index_by_id[ts3.id], "week_type": "B"},
    ]))
    moved.timeslot_id = ts3.id
    moved.week_type = CourseWeekType.B
    db_session.commit()
    after_server = _server_score(db_session)

    _assert_same(after_local, after_server)
    assert after_local != before
    assert "Minimize timetable disruption" not in after_local["matches"]


def test_wasm_engine_has_the_rules_version_of_the_server():
    """Le moteur du navigateur et celui du serveur, compilés depuis les mêmes sources, annoncent la
    même version des règles (`klepsydrix_solver_core::RULES_VERSION`) : sans quoi tout calcul fait
    dans le navigateur serait refusé (409 `SOLVER_ENGINE_OUTDATED`, audit d'architecture SEP-1).
    Échoue aussi quand l'un des deux binaires n'a pas été recompilé après un changement du cœur."""
    from backend.app.modules.timetable_solver.solver_routes import server_engine_version

    script = (
        "import fs from 'node:fs'; import path from 'node:path'; import { pathToFileURL } from 'node:url';"
        "const dir = process.argv[1];"
        "const wasm = await import(pathToFileURL(path.join(dir, 'klepsydrix_solver_wasm.js')).href);"
        "wasm.initSync({ module: fs.readFileSync(path.join(dir, 'klepsydrix_solver_wasm_bg.wasm')) });"
        "process.stdout.write(wasm.rules_version());"
    )
    result = subprocess.run([NODE, "--input-type=module", "-e", script, str(PKG_DIR)],
                            capture_output=True, text=True, timeout=120, check=True)
    assert server_engine_version() is not None
    assert result.stdout == server_engine_version()
