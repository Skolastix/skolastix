"""
Mode exclusif pour le calcul fait dans le navigateur (audit d'architecture SEP-1, première partie ;
architecture.md §9.J) : prise du verrou avec un bail avant de lire le problème, version du moteur,
renouvellement, expiration paresseuse, enregistrement du résultat dans le même commit que la levée
du verrou, « déjà enregistré », reprise d'un bail échu par une écriture confirmée, fermeture de la
page (`sendBeacon`), reprise du calcul après la fermeture de son onglet (`/lease/resume`, seconde
partie de SEP-1), voile et arrêt réservés à l'auteur (`/status`, `/stop`).

Les « résolutions » sont simulées en mutant le JSON reçu, comme le ferait le Worker WASM : seuls le
câblage HTTP et les règles du verrou sont vérifiés ici. Trois comptes : Alice Dupont et Claire
Martin (groupe « Gestionnaire » : droit d'écrire les cours, pas administratrices), Admin Base
(groupe « Admin »). L'utilisateur d'une requête est choisi par l'en-tête de test `X-Test-User`.
"""
from datetime import timedelta

import pytest
from fastapi import Depends, Request
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.exclusive_mode import (
    JOB_IDLE,
    LEASE_SECONDS,
    claim_job,
    exclusive_mode_state,
    get_write_token,
    read_job,
    recover_job,
    request_job,
    utcnow,
)
from backend.app.core.models.access import ResGroup
from backend.app.core.models.base import Base
from backend.app.core.models.system_setting import SystemSetting
from backend.app.core.models.user import User
from backend.app.core.modules.security import ADMIN, GESTIONNAIRE, sync_rights
from backend.app.main import app
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_solver.solver_routes import server_engine_version
from backend.tests.db_test_utils import foreign_keys_enforced_in_tests, is_postgres_backend, make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_solver")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

USERS = {"dupont": ("Alice", "Dupont", GESTIONNAIRE), "martin": ("Claire", "Martin", GESTIONNAIRE), "admin": ("Admin", "Base", ADMIN)}


def _get_db(request: Request):
    db = TestSessionLocal()
    if request.headers.get("x-skolastix-take-over-solve") == "1":
        db.info["take_over_stale_solve"] = True
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _current_user(request: Request, db=Depends(get_db)):
    login = request.headers.get("x-test-user", "dupont")
    user = db.query(User).filter(User.email == f"{login}@example.fr").one()
    db.skolastix_user_id = user.id
    return user


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[current_db_user] = _current_user
    try:
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        sync_rights(session)
        for login, (first, last, group_name) in USERS.items():
            user = User.create(session, {"first_name": first, "last_name": last, "email": f"{login}@example.fr"})
            group = session.query(ResGroup).filter(ResGroup.name == group_name).one()
            group.update(session, {"user_ids": [*(u.id for u in group.users), user.id]})
        school = School.create(session, {"uai": "1234567A", "name": "Lycée Test"})
        discipline = Discipline.create(session, {"code": "GEN", "name": "Général"})
        subject = Subject.create(session, {"code": "MATH", "code_nomenclature": "NOM_MATH", "short_name": "Maths",
                                           "name": "Mathématiques", "discipline_id": discipline.id})
        teacher = Teacher.create(session, {"code": "T1", "first_name": "Prof", "last_name": "Un", "school_id": school.id})
        Timeslot.create(session, {"day_of_week": 1, "minutes_from_midnight": 480})
        Course.create(session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
        session.commit()
        yield session
    finally:
        session.close()
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


client = TestClient(app)


def _as(login: str, **headers) -> dict:
    return {"X-Test-User": login, **headers}


def _user_id(db, login: str) -> str:
    return str(db.query(User).filter(User.email == f"{login}@example.fr").one().id)


def _claim(kind: str = "COURSE_PLACEMENT", login: str = "dupont", engine_version: str = None):
    return client.post(f"/api/solver/{kind}/claim", headers=_as(login),
                       json={"engine_version": engine_version or server_engine_version(), "params": {}})


def _solved(lease: str, kind: str = "COURSE_PLACEMENT", login: str = "dupont"):
    """Lit le problème sous bail et le « résout » comme le Worker : premier créneau pour chaque cours."""
    response = client.get(f"/api/solver/{kind}/problem", params={"lease": lease}, headers=_as(login))
    assert response.status_code == 200, response.text
    body = response.json()
    schedule = body["schedule"]
    for course in schedule["courses"]:
        week_type = course.pop("week_type")
        course["week_type_choice_idx"] = course["week_type_range"].index(week_type) if week_type in course["week_type_range"] else None
        course["timeslot_idx"] = 0
    return {"schedule": schedule, "id_by_index": body["id_by_index"], "lease_id": lease, "engine_version": server_engine_version()}


def _post_result(payload: dict, kind: str = "COURSE_PLACEMENT", login: str = "dupont"):
    return client.post(f"/api/solver/{kind}/result", headers=_as(login), json=payload)


def _write(login: str = "martin", take_over: bool = False):
    """Une écriture de planning quelconque d'un autre utilisateur : une salle créée."""
    headers = _as(login, **({"X-Skolastix-Take-Over-Solve": "1"} if take_over else {}))
    session = TestSessionLocal()
    try:
        school_id = session.query(School).one().id
    finally:
        session.close()
    return client.post("/api/generic/classrooms", headers=headers, json={"code": "S1", "name": "Salle 1", "school_id": school_id})


def _expire_lease(db) -> None:
    db.execute(update(exclusive_mode_state).values(
        lease_expires_at=utcnow() - timedelta(seconds=1), lease_renewed_at=utcnow() - timedelta(seconds=LEASE_SECONDS + 60)))
    db.commit()


def _placed(db) -> bool:
    db.expire_all()
    return db.query(Course).one().timeslot_id is not None


# --- Prise du verrou et version du moteur (points 1 et 2) -------------------------------------

def test_claim_locks_the_base_and_a_concurrent_write_is_refused(db):
    claimed = _claim()
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["lease_seconds"] == LEASE_SECONDS
    job = read_job(db)
    assert job["status"] == "running" and job["exclusive_active"] and job["kind"] == "client:COURSE_PLACEMENT"
    assert job["requested_by"] == _user_id(db, "dupont")

    refused = _write("martin")
    assert refused.status_code == 423


def test_grid_gesture_keeps_the_exclusive_mode_and_the_write_token(db):
    """Audit GEN-5 : un geste de la grille passe par l'appel générique d'une méthode de `Course`
    (`set_placement`) ; il garde le verrou du calcul (423 `SOLVE_IN_PROGRESS`) et le jeton
    d'écriture (409 `WRITE_TOKEN_STALE`), dans l'enveloppe d'erreur commune."""
    course_id = db.query(Course).one().id
    timeslot_id = db.query(Timeslot).order_by(Timeslot.id).first().id
    gesture = f"/api/generic/courses/{course_id}/call/set_placement"

    stale = client.post(gesture, headers=_as("martin", **{"X-Write-Token": "jeton-perime"}), json={"kwargs": {"timeslot_id": timeslot_id}})
    assert stale.status_code == 409 and stale.json()["code"] == "WRITE_TOKEN_STALE"
    assert stale.headers["X-Write-Token"] == get_write_token(db)

    assert _claim().status_code == 200
    refused = client.post(gesture, headers=_as("martin"), json={"kwargs": {"timeslot_id": timeslot_id}})
    assert refused.status_code == 423 and refused.json()["code"] == "SOLVE_IN_PROGRESS"
    assert not _placed(db)


def test_place_displacing_with_form_values_keeps_the_exclusive_mode_and_the_write_token(db):
    """« Retirer et placer » depuis une fiche (place et champs de la fiche, `values`) : même appel
    générique, mêmes garde-fous que les gestes de la grille ; rien n'est écrit."""
    course_id = db.query(Course).one().id
    timeslot_id = db.query(Timeslot).order_by(Timeslot.id).first().id
    call = f"/api/generic/courses/{course_id}/call/place_displacing"
    kwargs = {"timeslot_id": timeslot_id, "displace_ids": [], "values": {"is_co_teaching": True}}

    stale = client.post(call, headers=_as("martin", **{"X-Write-Token": "jeton-perime"}), json={"kwargs": kwargs})
    assert stale.status_code == 409 and stale.json()["code"] == "WRITE_TOKEN_STALE"

    assert _claim().status_code == 200
    refused = client.post(call, headers=_as("martin"), json={"kwargs": kwargs})
    assert refused.status_code == 423 and refused.json()["code"] == "SOLVE_IN_PROGRESS"
    assert not _placed(db)
    db.expire_all()
    assert db.query(Course).one().is_co_teaching is False


def test_engine_of_another_version_is_refused_before_anything_is_locked(db):
    refused = _claim(engine_version="0.0.0+ancien")
    assert refused.status_code == 409
    assert refused.json()["code"] == "SOLVER_ENGINE_OUTDATED"
    assert read_job(db)["status"] == JOB_IDLE


def test_second_claim_is_refused_while_a_solve_runs(db):
    assert _claim().status_code == 200
    second = _claim(login="martin")
    assert second.status_code == 423
    assert second.json()["code"] == "SOLVE_IN_PROGRESS"
    assert "Alice Dupont" in second.json()["message"]


def test_claim_is_refused_while_a_server_solve_is_queued(db):
    assert request_job(db, "COURSE_PLACEMENT", {}, user=_user_id(db, "martin"))
    assert _claim().status_code == 423


def test_problem_needs_the_current_lease(db):
    missing = client.get("/api/solver/COURSE_PLACEMENT/problem", headers=_as("dupont"))
    assert missing.status_code == 422
    assert missing.json()["code"] == "SOLVE_LEASE_REQUIRED"
    # L'aide au placement et le score du navigateur lisent le même problème sans bail.
    assert client.get("/api/solver/COURSE_PLACEMENT/problem", params={"preview": "true"}, headers=_as("dupont")).status_code == 200
    unknown = client.get("/api/solver/COURSE_PLACEMENT/problem", params={"lease": "inconnu"}, headers=_as("dupont"))
    assert unknown.status_code == 409 and unknown.json()["code"] == "SOLVE_LEASE_LOST"


# --- Enregistrement du résultat (point 4) --------------------------------------------------------

def test_result_is_saved_and_the_lock_lifted_in_the_same_commit(db):
    lease = _claim().json()["lease_id"]
    token_before = get_write_token(db)
    saved = _post_result(_solved(lease))
    assert saved.status_code == 200 and saved.json()["status"] == "success"
    assert _placed(db)
    job = read_job(db)
    assert job["status"] == JOB_IDLE and not job["exclusive_active"] and job["lease_id"] is None
    assert job["last_lease_id"] == lease and job["last_lease_outcome"] == "done"
    assert get_write_token(db) != token_before
    assert _write("martin").status_code == 200


def test_result_sent_twice_is_already_saved(db):
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    assert _post_result(payload).status_code == 200
    again = _post_result(payload)
    assert again.status_code == 200
    assert again.json() == {"status": "already_saved"}


def test_stopped_result_is_saved_with_its_outcome(db):
    lease = _claim().json()["lease_id"]
    assert _post_result({**_solved(lease), "cancelled": True}).status_code == 200
    assert read_job(db)["outcome"] == "stopped"


def test_result_without_lease_is_refused(db):
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    payload.pop("lease_id")
    refused = _post_result(payload)
    assert refused.status_code == 422 and refused.json()["code"] == "SOLVE_LEASE_REQUIRED"
    assert not _placed(db)


def test_result_body_is_validated_by_its_model(db):
    # Corps typé (audit SEP-3, `SolverResultBody`) : un champ manquant ou du mauvais type est refusé
    # par la validation, avec l'enveloppe d'erreur commune, avant toute écriture.
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    missing = _post_result({key: value for key, value in payload.items() if key != "id_by_index"})
    assert missing.status_code == 422 and missing.json()["code"] == "VALIDATION_ERROR"
    wrong = _post_result({**payload, "course_ids": "4,9"})
    assert wrong.status_code == 422 and wrong.json()["code"] == "VALIDATION_ERROR"
    assert not _placed(db)
    # Le bail est toujours là : le bon corps est ensuite enregistré.
    saved = _post_result(payload)
    assert saved.status_code == 200 and saved.json()["status"] == "success"
    assert set(saved.json()) <= {"status", "hard_score", "medium_score", "soft_score", "next"}


def test_result_of_another_engine_is_refused_and_the_lock_given_back(db):
    lease = _claim().json()["lease_id"]
    refused = _post_result({**_solved(lease), "engine_version": "0.0.0+ancien"})
    assert refused.status_code == 409 and refused.json()["code"] == "SOLVER_ENGINE_OUTDATED"
    assert not _placed(db)
    assert read_job(db)["status"] == JOB_IDLE


def test_kept_lease_holds_the_lock_until_the_last_solve(db):
    """Passe souple d'un placement de sélection, ou phase « salles » du pipeline « Optimiser » : le
    même bail sert jusqu'au dernier calcul ; le résultat intermédiaire change déjà le jeton."""
    lease = _claim().json()["lease_id"]
    token_before = get_write_token(db)
    first = _post_result({**_solved(lease), "keep_lease": True})
    assert first.status_code == 200
    assert _placed(db)
    assert get_write_token(db) != token_before
    assert read_job(db)["lease_id"] == lease
    assert _write("martin").status_code == 423
    second = _post_result({**_solved(lease), "step": 2})
    assert second.status_code == 200 and second.json()["status"] == "success"
    assert read_job(db)["status"] == JOB_IDLE


def test_a_kept_step_sent_twice_is_not_written_again(db):
    """Réponse perdue sur un résultat intermédiaire : le renvoi de la même étape n'est pas rejoué
    (la mutation « salles → groupes » du pipeline n'est pas idempotente)."""
    lease = _claim().json()["lease_id"]
    payload = {**_solved(lease), "keep_lease": True, "step": 1}
    assert _post_result(payload).json()["status"] == "success"
    token = get_write_token(db)
    again = _post_result(payload)
    assert again.json() == {"status": "already_saved"}
    assert get_write_token(db) == token
    assert _post_result({**_solved(lease), "step": 2}).json()["status"] == "success"
    assert read_job(db)["status"] == JOB_IDLE


def test_release_gives_the_lock_back_without_a_new_token(db):
    lease = _claim().json()["lease_id"]
    token_before = get_write_token(db)
    released = client.post("/api/solver/lease/release", headers=_as("dupont"), json={"lease_id": lease, "outcome": "failed"})
    assert released.json() == {"status": "released"}
    assert read_job(db)["status"] == JOB_IDLE and get_write_token(db) == token_before
    again = client.post("/api/solver/lease/release", headers=_as("dupont"), json={"lease_id": lease})
    assert again.json() == {"status": "gone"}


# --- Expiration paresseuse (point 3, cas 1 à 4 du tableau) ---------------------------------------

def test_stale_lease_not_taken_over_is_renewed_and_the_result_saved(db):
    """Cas 1 : personne n'a eu besoin de la base pendant la coupure."""
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    _expire_lease(db)
    # /status ne reprend rien : il signale seulement le bail échu.
    status = client.get("/api/solver/status", headers=_as("martin")).json()
    assert status["status"] == "SOLVING" and status["lease_stale"] is True
    assert client.post("/api/solver/lease/renew", headers=_as("dupont"), json={"lease_id": lease}).status_code == 200
    assert read_job(db)["lease_expires_at"] > utcnow()
    assert _post_result(payload).status_code == 200
    assert _placed(db)


def test_write_on_a_stale_lease_asks_for_confirmation_then_takes_it_over(db):
    """Cas 3 : une collègue écrit pendant la coupure ; le résultat arrivé ensuite est refusé."""
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    _expire_lease(db)

    asked = _write("martin")
    assert asked.status_code == 409
    body = asked.json()
    assert body["code"] == "SOLVE_LEASE_STALE" and "Alice Dupont" in body["message"]
    assert read_job(db)["lease_id"] == lease  # rien de repris sans confirmation

    assert _write("martin", take_over=True).status_code == 200
    job = read_job(db)
    assert job["status"] == JOB_IDLE and not job["exclusive_active"]
    assert job["last_lease_id"] == lease and job["last_lease_outcome"] == "interrupted"
    assert job["last_lease_taken_by"] == _user_id(db, "martin")

    renew = client.post("/api/solver/lease/renew", headers=_as("dupont"), json={"lease_id": lease})
    assert renew.status_code == 409 and renew.json()["code"] == "SOLVE_LEASE_LOST"
    lost = _post_result(payload)
    assert lost.status_code == 409
    assert lost.json()["code"] == "SOLVE_LEASE_LOST"
    assert lost.json()["details"]["taken_by_name"] == "Claire Martin"
    assert not _placed(db)


def test_take_over_rolls_back_with_a_failed_write(db):
    """La reprise part dans la transaction de l'écriture : si celle-ci échoue, le bail reste."""
    lease = _claim().json()["lease_id"]
    _expire_lease(db)
    session = TestSessionLocal()
    try:
        session.info["take_over_stale_solve"] = True
        school = session.query(School).one()
        Classroom.create(session, {"code": "S2", "name": "Salle 2", "school_id": school.id})
        session.flush()  # la reprise a eu lieu dans cette transaction…
        session.rollback()  # …qui échoue
    finally:
        session.close()
    assert read_job(db)["lease_id"] == lease


def test_another_solve_takes_over_a_stale_lease(db):
    """Cas 4 : une collègue lance un calcul pendant la coupure ; il démarre normalement."""
    lease = _claim().json()["lease_id"]
    _expire_lease(db)
    second = _claim(login="martin")
    assert second.status_code == 200
    job = read_job(db)
    assert job["requested_by"] == _user_id(db, "martin") and job["lease_id"] == second.json()["lease_id"]
    assert job["last_lease_id"] == lease and job["last_lease_outcome"] == "interrupted"
    assert client.post("/api/solver/lease/renew", headers=_as("dupont"), json={"lease_id": lease}).status_code == 409


def test_server_solve_request_takes_over_a_stale_lease(db):
    _claim()
    _expire_lease(db)
    assert request_job(db, "COURSE_PLACEMENT", {}, user=_user_id(db, "martin"))
    assert read_job(db)["status"] == "queued"


def test_executor_recovery_leaves_a_browser_solve_alone(db):
    lease = _claim().json()["lease_id"]
    assert recover_job(db) is None
    assert read_job(db)["lease_id"] == lease


# --- Fermeture de la page (point 6) --------------------------------------------------------------

def test_lease_marked_stale_on_page_close_is_taken_over_by_the_first_write(db, monkeypatch):
    from backend.app.core.api import exclusive_mode_endpoints
    from backend.app.core.instance_session import require_instance_session

    lease = _claim().json()["lease_id"]
    monkeypatch.setattr(exclusive_mode_endpoints.db_registry, "is_known_slug", lambda slug: slug == "college")
    monkeypatch.setattr(exclusive_mode_endpoints.db_registry, "sessionmaker_for", lambda slug: TestSessionLocal)
    monkeypatch.setattr(exclusive_mode_endpoints, "identity_valid_in", lambda session, slug: True)
    app.dependency_overrides[require_instance_session] = lambda: object()
    try:
        # `sendBeacon` : corps texte, aucun en-tête personnalisé (ni base, ni jeton).
        beacon = client.post("/api/exclusive-mode/lease/stale", content=f'{{"database": "college", "lease_id": "{lease}"}}',
                             headers={"Content-Type": "text/plain;charset=UTF-8"})
        assert beacon.status_code == 204
        unknown = client.post("/api/exclusive-mode/lease/stale", content=f'{{"database": "autre", "lease_id": "{lease}"}}')
        assert unknown.status_code == 403
    finally:
        app.dependency_overrides.pop(require_instance_session, None)

    job = read_job(db)
    assert job["lease_id"] == lease and job["lease_expires_at"] <= utcnow()  # échu, pas rendu
    assert _write("martin").json()["code"] == "SOLVE_LEASE_STALE"
    assert _write("martin", take_over=True).status_code == 200


def test_page_close_route_needs_an_instance_session(db):
    assert client.post("/api/exclusive-mode/lease/stale", content='{"database": "x", "lease_id": "y"}').status_code == 401


# --- Reprise après la fermeture de l'onglet (point 7) -------------------------------------------

def _resume(lease: str, login: str = "dupont", engine_version: str = None):
    return client.post("/api/solver/lease/resume", headers=_as(login),
                       json={"lease_id": lease, "engine_version": engine_version or server_engine_version()})


def test_resume_is_accepted_when_nobody_wrote_and_gives_a_new_lease(db):
    lease = _claim().json()["lease_id"]
    payload = _solved(lease)
    _expire_lease(db)  # onglet fermé : bail échu (sendBeacon), mais personne n'a eu besoin de la base
    resumed = _resume(lease)
    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["status"] == "resumed" and body["kind"] == "COURSE_PLACEMENT"
    assert body["renew_seconds"] == 60
    new_lease = body["lease_id"]
    assert new_lease != lease
    job = read_job(db)
    assert job["lease_id"] == new_lease and job["lease_expires_at"] > utcnow()  # échéance repoussée
    # L'ancien identifiant ne vaut plus rien : un vieil onglet ne peut ni renouveler ni enregistrer.
    assert client.post("/api/solver/lease/renew", headers=_as("dupont"), json={"lease_id": lease}).status_code == 409
    assert _post_result(payload).json()["code"] == "SOLVE_LEASE_LOST"
    # Le calcul repris enregistre son résultat avec le nouveau bail, et lève le verrou.
    assert _post_result({**payload, "lease_id": new_lease}).status_code == 200
    assert _placed(db) and read_job(db)["exclusive_active"] is False


def test_resume_is_refused_when_someone_wrote_meanwhile(db):
    lease = _claim().json()["lease_id"]
    _expire_lease(db)
    assert _write("martin", take_over=True).status_code == 200  # la grille a été modifiée
    refused = _resume(lease)
    assert refused.status_code == 409
    body = refused.json()
    assert body["code"] == "SOLVE_LEASE_LOST"
    assert body["details"]["taken_by_name"] == "Claire Martin" and body["details"]["taken_at"].endswith("Z")


def test_resume_is_refused_after_another_solve_took_the_base(db):
    lease = _claim().json()["lease_id"]
    _expire_lease(db)
    assert _claim(login="martin").status_code == 200
    refused = _resume(lease)
    assert refused.status_code == 409 and refused.json()["details"]["taken_by_name"] == "Claire Martin"


@pytest.fixture
def db_one_connection_per_thread(request, tmp_path, monkeypatch):
    """
    La base `db`, mais sur un fichier SQLite où chaque requête a sa propre connexion. La base en
    mémoire des autres tests (`StaticPool`) n'a qu'UNE connexion : deux requêtes simultanées s'y
    croisaient (`sqlite3.InterfaceError: bad parameter or other API misuse`), selon l'ordre où les
    fils d'exécution passaient — un échec intermittent, et pas la concurrence qu'on veut éprouver.
    PostgreSQL a déjà une connexion par session.
    """
    if not is_postgres_backend():
        from sqlalchemy import create_engine, event

        engine = create_engine(f"sqlite:///{tmp_path / 'resume.db'}", connect_args={"check_same_thread": False})
        if not foreign_keys_enforced_in_tests():  # comme make_test_engine
            event.listen(engine, "connect", lambda connection, _record: connection.execute("PRAGMA foreign_keys = OFF"))
        monkeypatch.setitem(globals(), "test_engine", engine)
        monkeypatch.setitem(globals(), "TestSessionLocal", sessionmaker(autocommit=False, autoflush=False, bind=engine))
        request.addfinalizer(engine.dispose)
    return request.getfixturevalue("db")


def test_only_one_of_two_simultaneous_resumes_succeeds(db_one_connection_per_thread):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    db = db_one_connection_per_thread
    lease = _claim().json()["lease_id"]
    _expire_lease(db)
    barrier = Barrier(2)

    def resume_once(_):
        barrier.wait()
        return _resume(lease)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(resume_once, range(2)))
    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 409]
    winner = next(response for response in responses if response.status_code == 200).json()["lease_id"]
    assert read_job(db)["lease_id"] == winner


def test_resume_lease_is_a_compare_and_set(db):
    from backend.app.core.exclusive_mode import resume_lease

    lease = _claim().json()["lease_id"]
    first = resume_lease(db, lease)
    assert first is not None and first != lease
    assert resume_lease(db, lease) is None  # le même ancien bail, présenté une seconde fois
    assert read_job(db)["lease_id"] == first


def test_resume_after_the_result_was_saved_is_already_saved(db):
    lease = _claim().json()["lease_id"]
    assert _post_result(_solved(lease)).status_code == 200
    assert _resume(lease).json() == {"status": "already_saved"}


def test_resume_of_another_users_solve_is_forbidden(db):
    lease = _claim().json()["lease_id"]
    refused = _resume(lease, login="martin")
    assert refused.status_code == 403 and refused.json()["code"] == "SOLVE_RESUME_FORBIDDEN"
    assert read_job(db)["lease_id"] == lease  # rien n'a changé


def test_resume_with_another_engine_gives_the_lock_back(db):
    lease = _claim().json()["lease_id"]
    token = get_write_token(db)
    refused = _resume(lease, engine_version="ancien-moteur")
    assert refused.status_code == 409 and refused.json()["code"] == "SOLVER_ENGINE_OUTDATED"
    job = read_job(db)
    assert job["status"] == JOB_IDLE and job["exclusive_active"] is False
    assert job["last_lease_outcome"] == "interrupted" and get_write_token(db) == token


def test_abandoning_a_resumable_solve_releases_it_as_interrupted(db):
    lease = _claim().json()["lease_id"]
    new_lease = _resume(lease).json()["lease_id"]
    released = client.post("/api/solver/lease/release", headers=_as("dupont"), json={"lease_id": new_lease, "outcome": "interrupted"})
    assert released.json() == {"status": "released"}
    job = read_job(db)
    assert job["status"] == JOB_IDLE and job["last_lease_outcome"] == "interrupted"


# --- Voile et arrêt réservés à l'auteur (point 8) ------------------------------------------------

def test_status_tells_whose_browser_solve_it_is(db):
    _claim()
    mine = client.get("/api/solver/status", headers=_as("dupont")).json()
    theirs = client.get("/api/solver/status", headers=_as("martin")).json()
    for status in (mine, theirs):
        assert status["status"] == "SOLVING" and status["mode"] == "client"
        assert status["kind"] == "COURSE_PLACEMENT" and status["progress"] is None
        assert status["requested_by_name"] == "Alice Dupont" and status["can_stop"] is False
        assert status["lease_stale"] is False
    assert mine["is_mine"] is True and theirs["is_mine"] is False


def _server_job(db, login: str = "dupont") -> None:
    assert request_job(db, "COURSE_PLACEMENT", {}, user=_user_id(db, login))
    assert claim_job(db) is not None


@pytest.fixture
def stub_executor(monkeypatch):
    """L'exécuteur des calculs remplacé : il dit « en cours » et note les arrêts demandés."""
    from backend.app.modules.timetable_solver import timetable_routes

    stops = []

    class _Client:
        def status(self, slug, db=None):
            from backend.app.modules.timetable_solver.models.executor_channel import _status_from_base
            return _status_from_base(slug, db)

        def stop(self, slug, db=None):
            stops.append(slug)
            return True

    monkeypatch.setattr(timetable_routes, "get_client", lambda: _Client())
    return stops


def test_status_tells_whose_server_solve_it_is(db, stub_executor):
    _server_job(db, "dupont")
    mine = client.get("/api/solver/status", headers=_as("dupont")).json()
    theirs = client.get("/api/solver/status", headers=_as("martin")).json()
    admin = client.get("/api/solver/status", headers=_as("admin")).json()
    assert mine["mode"] == "server" and mine["is_mine"] is True and mine["can_stop"] is True
    assert theirs["is_mine"] is False and theirs["can_stop"] is False
    assert admin["is_mine"] is False and admin["can_stop"] is True


def test_stop_is_reserved_to_the_author_and_the_base_admins(db, stub_executor):
    _server_job(db, "dupont")
    refused = client.post("/api/solver/stop", headers=_as("martin"))
    assert refused.status_code == 403 and refused.json()["code"] == "SOLVE_STOP_FORBIDDEN"
    assert stub_executor == []
    assert client.post("/api/solver/stop", headers=_as("dupont")).status_code == 200
    assert client.post("/api/solver/stop", headers=_as("admin")).status_code == 200
    assert len(stub_executor) == 2
    assert read_job(db)["stop_requested_by"] == _user_id(db, "admin")


def test_a_browser_solve_cannot_be_stopped_from_elsewhere(db, stub_executor):
    _claim()
    for login in ("dupont", "martin", "admin"):
        refused = client.post("/api/solver/stop", headers=_as(login))
        assert refused.status_code == 403
    assert stub_executor == []


def test_end_notification_names_who_stopped_the_solve(db, monkeypatch):
    from backend.app.modules.timetable_solver.models import executor

    _server_job(db, "dupont")
    db.execute(update(exclusive_mode_state).values(
        job_status=JOB_IDLE, job_outcome="stopped", exclusive_active=False, job_stop_requested_by=_user_id(db, "admin")))
    db.commit()
    sent = []
    monkeypatch.setattr(executor.notifications, "is_enabled", lambda: True)
    monkeypatch.setattr(executor.notifications, "notify", lambda slug, user_id, event, title, body, url: sent.append((user_id, event, body)))
    executor._notify_job_end(lambda slug: TestSessionLocal(), "college")
    assert sent == [(int(_user_id(db, "dupont")), "solver_stopped", "Placement automatique : calcul arrêté par Admin Base.")]
