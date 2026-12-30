import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from backend.app.main import app
from backend.app.core.database import SessionLocal, engine
from backend.app.core.models.base import Base
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.discipline import Discipline
from backend.app.modules.base_school.models.subject import Subject
from backend.app.modules.base_school.models.teacher import Teacher
from backend.app.modules.timetable_base.models.classroom import Classroom
from backend.app.modules.base_school.models.division import Division
from backend.app.modules.timetable_base.models.timeslot import Timeslot
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.course_classroom_requirement import CourseClassroomRequirement
from backend.app.modules.base_school.models.group import Partition, ClassPart, Group

from sqlalchemy.orm import sessionmaker
from backend.app.core.database import get_db, current_db_user, DEFAULT_DB_NAME
from backend.tests.db_test_utils import make_test_engine, make_admin_user_override


def _call_course(client, course_id, method, kwargs):
    """Geste de la grille sur un cours : méthode de `Course` appelée par le mécanisme générique
    (audit d'architecture GEN-5, models/course_placement_actions.py)."""
    return client.post(f"/api/generic/courses/{course_id}/call/{method}", json={"kwargs": kwargs})


def _call_courses(client, method, kwargs):
    """Geste de la grille sur plusieurs cours : méthode de classe de `Course`."""
    return client.post(f"/api/generic/courses/call/{method}", json={"kwargs": kwargs})


def _place(client, course_id, vals):
    """Placer, retirer, épingler, changer la salle, la semaine ou la durée d'un cours."""
    return _call_course(client, course_id, "set_placement", vals)

# Voir db_test_utils.py : SQLite en mémoire (StaticPool, un seul connexion partagée) par défaut,
# PostgreSQL local si SKOLASTIX_TEST_DB_BACKEND=postgres.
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
    # Pose un vrai admin plutôt que de neutraliser la dépendance : ces tests passent donc PAR le
    # moteur de droits au lieu de le court-circuiter (voir db_test_utils.make_admin_user_override).
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    yield
    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(current_db_user, None)

# Données de départ qui utilisent des champs du module base_school_french (codes nationaux…) :
# ignoré quand la suite tourne sans lui (voir architecture.md § 28.D).
pytestmark = pytest.mark.requires_modules("base_school_french")

def mock_start_course_placement(school_id=None, slug=None):
    """Appelée DIRECTEMENT par les tests qui exercaient jadis `POST /api/timetable/course-
    placement` (endpoint retiré — inutilisé par le frontend, voir plan_migration_multi_solver.md ;
    le vrai déclenchement passe par le RPC générique du wizard, qui appelle `start_course_
    placement_async` sans jamais transiter par cette route HTTP) : exécute la même orchestration
    (_run_job_phases, une seule phase COURSE_PLACEMENT) de façon SYNCHRONE dans le thread de
    l'appelant, plutôt que dans un thread d'arrière-plan — pour que l'assertion suivante n'ait pas
    à sonder /status en boucle."""
    # Import paresseux : Timefold est optionnel (requirements-with-timefold.txt) — sans lui, seuls
    # les tests qui passent par ici sont marqués « skipped » (conftest.py), pas tout ce fichier.
    import backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter
    # Le code du module timetable_solver n'est importé qu'ici, dans les tests qui le demandent :
    # sans le module, importer son paquet chargerait quand même ses assistants.
    import backend.app.modules.timetable_solver.models.solver_orchestration
    from backend.app.modules.timetable_solver.models.config import solver_config
    from backend.app.modules.timetable_solver.models.engine_protocol import TerminationPolicy
    db = TestSessionLocal()
    try:
        phases = [{
            "kind": "COURSE_PLACEMENT",
            "engine": backend.app.modules.timetable_solver.models.timefold_engine.course_placement_adapter.TIMEFOLD_COURSE_PLACEMENT,
            "policy": TerminationPolicy(
                best_score_feasible=True, spent_limit_seconds=solver_config.course_placement_ceiling_seconds,
            ),
        }]
        # Demande puis prise en charge (verrou posé), comme le feraient le site puis l'exécuteur.
        from backend.app.core.exclusive_mode import claim_job, request_job
        request_job(db, "COURSE_PLACEMENT", {"school_id": school_id})
        claim_job(db)
        backend.app.modules.timetable_solver.models.solver_orchestration._run_job_phases(db, db, school_id, slug, "COURSE_PLACEMENT", phases)
    finally:
        db.close()

client = TestClient(app)

@pytest.fixture(scope="function")
def db_session():
    # Recréation des tables sur la base de test isolée
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        # Création des ressources socle indispensables (école, discipline, matière)
        school = School(uai="1234567A", name="Lycée Test")
        school._via_crud_mixin_create = True
        db.add(school)
        db.commit()
        
        from backend.app.core.models.system_setting import SystemSetting
        setting = SystemSetting(key="STANDARD_TIMESLOT_DURATION", value="30")
        setting._via_crud_mixin_create = True
        db.add(setting)
        db.commit()
        
        discipline = Discipline(code="GEN", name="Général")
        discipline._via_crud_mixin_create = True
        db.add(discipline)
        db.commit()
        
        subject = Subject(
            code="MATH",
            code_nomenclature="NOM_MATH",
            short_name="Maths",
            name="Mathématiques",
            discipline_id=discipline.id
        )
        subject._via_crud_mixin_create = True
        db.add(subject)
        db.commit()
        
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)

def test_business_validation_error_is_400_through_the_real_pipeline(db_session: Session):
    """
    Bout en bout sur l'application RÉELLE (middlewares, dépendances de routeur, gestionnaires
    d'exceptions), et pas seulement sur l'app jetable de test_error_handlers.py : une ValueError
    métier levée par un modèle doit toujours ressortir en 400 avec son message, maintenant que les
    endpoints génériques ne traduisent plus les exceptions eux-mêmes (voir architecture.md §18.J).
    """
    school = db_session.query(School).first()
    created = client.post("/api/generic/classrooms", json={
        "code": "S101", "name": "Salle 101", "school_id": school.id,
    })
    assert created.status_code == 200
    classroom_id = created.json()["id"]

    # Classroom.update() lève ValueError (« une salle ne peut pas être son propre groupe parent »).
    response = client.patch(f"/api/generic/classrooms/{classroom_id}", json={"parent_classroom_id": classroom_id})
    assert response.status_code == 400
    assert "son propre groupe parent" in response.json()["detail"]


def test_integrity_error_is_400_and_hides_the_sql(db_session: Session):
    """
    Contrainte d'unicité violée (Classroom.code) : 400, et surtout aucun fragment de requête SQL
    dans le message renvoyé au client (voir error_handlers.integrity_error_handler).
    """
    school = db_session.query(School).first()
    payload = {"code": "S999", "name": "Salle 999", "school_id": school.id}
    assert client.post("/api/generic/classrooms", json=payload).status_code == 200

    response = client.post("/api/generic/classrooms", json=payload)
    assert response.status_code == 400
    assert "INSERT INTO" not in response.json()["detail"]


def test_report_endpoint_returns_a_pdf_with_a_filename(db_session: Session):
    """
    Bout en bout sur l'application réelle : l'endpoint générique d'impression doit rendre un vrai
    PDF ET annoncer son nom de fichier, que le frontend lit depuis Content-Disposition (voir
    services/api.ts::downloadReport). Sans cet en-tête, tout document téléchargé retomberait sur
    un nom générique.
    """
    response = client.get("/api/report/course_list")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "liste-des-cours-" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")


def test_report_endpoint_through_the_print_pool(db_session: Session, monkeypatch):
    """Même bout en bout, la conversion passant cette fois par un processus d'impression
    (`printing.workers`, architecture.md §22.J) : même PDF, même nom de fichier."""
    from backend.app.core.config import settings
    from backend.app.core.pdf import pool

    monkeypatch.setattr(settings.printing, "workers", 1)
    monkeypatch.setattr(pool, "_pool", None)
    try:
        response = client.get("/api/report/course_list")
        assert pool._pool is not None, "la conversion n'est pas passée par le pool"
    finally:
        pool.shutdown_pool()
    assert response.status_code == 200
    assert "liste-des-cours-" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")


@pytest.mark.parametrize("error_name, status", [
    ("PrintQueueFullError", 503),  # passager : l'interface propose de réessayer
    ("PrintTimeoutError", 504),    # pas passager : réessayer échouerait de même
    ("PrintEngineError", 500),
])
def test_print_errors_map_to_http_statuses(db_session: Session, monkeypatch, error_name, status):
    """Seul l'état passager du pool est un 503 (architecture.md §22.J) : l'interface le présente
    comme une information, tout le reste comme une erreur."""
    from backend.app.core.api import report
    from backend.app.core.pdf import pool

    async def failing_conversion(html, base_url):
        raise getattr(pool, error_name)("message traduit")

    monkeypatch.setattr(report, "convert_pdf", failing_conversion)
    response = client.get("/api/report/course_list")
    assert response.status_code == status
    assert response.json()["detail"] == "message traduit"


def test_report_endpoint_html_format_is_readable(db_session: Session):
    """`?format=html` — le rendu d'itération/débogage, emprunté à /report/html/ d'Odoo."""
    response = client.get("/api/report/course_list?format=html")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Liste des cours" in response.text


def test_unknown_report_is_404(db_session: Session):
    assert client.get("/api/report/rapport_inexistant").status_code == 404


def test_report_registry_lists_available_reports(db_session: Session):
    response = client.get("/api/report/registry")
    assert response.status_code == 200
    assert any(r["name"] == "course_list" and r["resource"] == "courses" for r in response.json())


def test_generic_timeslots_active_filter(db_session: Session):
    # STANDARD_TIMESLOT_DURATION vaut 30 (fixture db_session) : les deux créneaux, multiples de
    # 30, sont valides à la création (voir Timeslot._validate_hour_overflow, qui ne bloque QUE la
    # création). On fait ensuite passer la durée standard à 60 : le créneau à la minute 510
    # (multiple de 30 mais pas de 60) devient inactif, celui à 480 (multiple des deux) reste
    # actif — Timeslot.active reflète la pertinence COURANTE de la durée standard, pas la
    # validité au moment de la création.
    still_active_ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    still_active_ts._via_crud_mixin_create = True
    now_inactive_ts = Timeslot(day_of_week=1, minutes_from_midnight=510)
    now_inactive_ts._via_crud_mixin_create = True
    db_session.add_all([still_active_ts, now_inactive_ts])
    db_session.commit()

    from backend.app.core.models.system_setting import SystemSetting
    setting = db_session.query(SystemSetting).filter(SystemSetting.key == "STANDARD_TIMESLOT_DURATION").first()
    setting._via_crud_mixin_update = True
    setting.value = "60"
    db_session.commit()

    response = client.get("/api/generic/timeslots?active=true")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert still_active_ts.id in ids
    assert now_inactive_ts.id not in ids

    response = client.get("/api/generic/timeslots?active=false")
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["items"]]
    assert now_inactive_ts.id in ids
    assert still_active_ts.id not in ids

def test_course_placement_endpoint(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    t = Teacher(code="PROF_A", first_name="Prof", last_name="A", school_id=school.id)
    c = Classroom(code="SALLE_A", name="Salle A", capacity=30, school_id=school.id)
    d = Division(code="DIV_6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)

    t._via_crud_mixin_create = True
    c._via_crud_mixin_create = True
    d._via_crud_mixin_create = True
    ts._via_crud_mixin_create = True
    db_session.add_all([t, c, d, ts])
    db_session.commit()

    course = Course(subject_id=subject.id, teachers=[t], divisions=[d], school_id=school.id, duration_minutes=30)
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    mock_start_course_placement(slug=DEFAULT_DB_NAME)

    db_session.refresh(course)
    assert course.timeslot_id is not None
    # Ce cours n'a aucune CourseClassroomRequirement (aucune salle demandée), et de toute façon
    # COURSE_PLACEMENT ne résout et n'écrit jamais la salle — voir plan salles §2 : la salle est
    # du seul ressort de CLASSROOM_ASSIGNMENT.
    assert (course.classroom_requirements[0].classroom_id if course.classroom_requirements else None) is None

def test_reset_timetable(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    t = Teacher(code="PROF_A", first_name="Prof", last_name="A", school_id=school.id)
    c = Classroom(code="SALLE_A", name="Salle A", capacity=30, school_id=school.id)
    d = Division(code="DIV_6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    
    t._via_crud_mixin_create = True
    c._via_crud_mixin_create = True
    d._via_crud_mixin_create = True
    ts._via_crud_mixin_create = True
    db_session.add_all([t, c, d, ts])
    db_session.commit()

    # Créer un cours déjà planifié
    req = CourseClassroomRequirement(classroom_id=c.id, quantity=1)
    req._via_crud_mixin_create = True
    course = Course(subject_id=subject.id, teachers=[t], divisions=[d], timeslot_id=ts.id, classroom_requirements=[req], school_id=school.id)
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    response = _call_courses(client, "reset_placements", {})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

    # Vérifier que le cours a bien été remis à NULL en base
    db_session.refresh(course)
    assert course.timeslot_id is None
    assert (course.classroom_requirements[0].classroom_id if course.classroom_requirements else None) == c.id

def test_update_course_success(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    t = Teacher(code="PROF_A", first_name="Prof", last_name="A", school_id=school.id)
    c = Classroom(code="SALLE_A", name="Salle A", capacity=30, school_id=school.id)
    d = Division(code="DIV_6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    
    t._via_crud_mixin_create = True
    c._via_crud_mixin_create = True
    d._via_crud_mixin_create = True
    ts._via_crud_mixin_create = True
    ts2._via_crud_mixin_create = True
    db_session.add_all([t, c, d, ts, ts2])
    db_session.commit()

    course = Course(subject_id=subject.id, teachers=[t], divisions=[d], school_id=school.id)
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    response = _place(client, course.id, {"timeslot_id": ts.id, "classroom_requirement_ids": [{"classroom_id": c.id, "quantity": 1}]})
    assert response.status_code == 200
    db_session.refresh(course)
    assert course.timeslot_id == ts.id
    assert (course.classroom_requirements[0].classroom_id if course.classroom_requirements else None) == c.id

def test_update_course_conflict(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    t = Teacher(code="PROF_A", first_name="Prof", last_name="A", school_id=school.id)
    c1 = Classroom(code="SALLE_A", name="Salle A", capacity=30, school_id=school.id)
    c2 = Classroom(code="SALLE_B", name="Salle B", capacity=25, school_id=school.id)
    d1 = Division(code="DIV_6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    d2 = Division(code="DIV_6B", name="6B", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    
    t._via_crud_mixin_create = True
    c1._via_crud_mixin_create = True
    c2._via_crud_mixin_create = True
    d1._via_crud_mixin_create = True
    d2._via_crud_mixin_create = True
    ts._via_crud_mixin_create = True
    ts2._via_crud_mixin_create = True
    db_session.add_all([t, c1, c2, d1, d2, ts, ts2])
    db_session.commit()

    # Le premier cours occupe Prof A sur le créneau ts
    req1 = CourseClassroomRequirement(classroom_id=c1.id, quantity=1)
    req1._via_crud_mixin_create = True
    course1 = Course(subject_id=subject.id, teachers=[t], divisions=[d1], timeslot_id=ts.id, classroom_requirements=[req1], school_id=school.id)
    # Le second cours est Prof A avec la classe d2 (actuellement non placé)
    course2 = Course(subject_id=subject.id, teachers=[t], divisions=[d2], school_id=school.id)
    
    course1._via_crud_mixin_create = True
    course2._via_crud_mixin_create = True
    db_session.add_all([course1, course2])
    db_session.commit()

    # Tenter de placer le second cours sur le même créneau avec la même prof (Conflit !)
    response = _place(client, course2.id, {"timeslot_id": ts.id, "classroom_requirement_ids": [{"classroom_id": c2.id, "quantity": 1}]})
    assert response.status_code == 409
    assert "conflit" in response.json()["detail"].lower()

def _conflict_setup(db_session):
    """Prof A a Maths avec 6B sur ts ; 6A a Français avec Prof B sur ts ; le cours à placer réunit
    Prof A et 6A (deux cours gênants, pour deux ressources différentes)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    prof_a = Teacher(code="PROF_CA", first_name="Prof", last_name="A", school_id=school.id)
    prof_b = Teacher(code="PROF_CB", first_name="Prof", last_name="B", school_id=school.id)
    d6a = Division(code="DIV_C6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    d6b = Division(code="DIV_C6B", name="6B", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=2, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=2, minutes_from_midnight=600)
    for obj in (prof_a, prof_b, d6a, d6b, ts, ts2):
        obj._via_crud_mixin_create = True
    db_session.add_all([prof_a, prof_b, d6a, d6b, ts, ts2])
    db_session.commit()
    maths_6b = Course(subject_id=subject.id, teachers=[prof_a], divisions=[d6b], timeslot_id=ts.id, school_id=school.id)
    francais_6a = Course(subject_id=subject.id, teachers=[prof_b], divisions=[d6a], timeslot_id=ts.id, school_id=school.id)
    maths_6a = Course(subject_id=subject.id, teachers=[prof_a], divisions=[d6a], school_id=school.id)
    for obj in (maths_6b, francais_6a, maths_6a):
        obj._via_crud_mixin_create = True
    db_session.add_all([maths_6b, francais_6a, maths_6a])
    db_session.commit()
    return ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a


def test_update_course_conflict_lists_every_blocking_course(db_session: Session):
    """Fenêtre de conflit (spec.md, « Déposer un cours sur un créneau occupé ») : la réponse 409
    liste TOUS les cours gênants, avec les ressources partagées, pas seulement le premier."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = _place(client, maths_6a.id, {"timeslot_id": ts.id})
    assert response.status_code == 409
    body = response.json()
    assert "conflit" in body["detail"].lower()
    by_course = {c["course_id"]: c for c in body["details"]["conflicts"]}
    assert set(by_course) == {maths_6b.id, francais_6a.id}
    assert by_course[maths_6b.id]["resources"] == [{"type": "teacher", "id": prof_a.id, "name": prof_a.display_name}]
    assert by_course[francais_6a.id]["resources"] == [{"type": "division", "id": d6a.id, "name": d6a.display_name}]
    assert by_course[maths_6b.id]["pinned"] is False


def test_place_displacing_removes_the_blocking_courses_and_places_in_one_go(db_session: Session):
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = _call_course(client, maths_6a.id, "place_displacing", {"timeslot_id": ts.id, "displace_ids": [maths_6b.id, francais_6a.id]})
    assert response.status_code == 200, response.text
    placed = {c["id"]: c["timeslot_id"] for c in response.json()["courses"]}
    assert placed == {maths_6a.id: ts.id, maths_6b.id: None, francais_6a.id: None}


def test_place_displacing_refuses_a_pinned_course_and_changes_nothing(db_session: Session):
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    francais_6a._via_crud_mixin_update = True
    francais_6a.is_pinned = True
    db_session.commit()
    response = _call_course(client, maths_6a.id, "place_displacing", {"timeslot_id": ts.id, "displace_ids": [maths_6b.id, francais_6a.id]})
    assert response.status_code == 400
    db_session.expire_all()
    assert db_session.get(Course, maths_6b.id).timeslot_id == ts.id
    assert db_session.get(Course, maths_6a.id).timeslot_id is None


def test_place_displacing_still_blocked_returns_409_and_rolls_back(db_session: Session):
    """Un seul des deux cours gênants retiré : rien n'est enregistré, la réponse liste ce qui gêne."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = _call_course(client, maths_6a.id, "place_displacing", {"timeslot_id": ts.id, "displace_ids": [maths_6b.id]})
    assert response.status_code == 409
    assert [c["course_id"] for c in response.json()["details"]["conflicts"]] == [francais_6a.id]
    db_session.expire_all()
    assert db_session.get(Course, maths_6b.id).timeslot_id == ts.id


def test_place_displacing_saves_the_form_values_with_the_place(db_session: Session):
    """« Retirer et placer » depuis une fiche (suivi de l'audit, décision n° 11) : les autres champs
    de la fiche (`values`) sont écrits avec la place, dans la même transaction. La place demandée
    l'emporte sur la même clé de `values`."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    prof_b = francais_6a.teachers[0]
    response = _call_course(client, maths_6a.id, "place_displacing", {
        "timeslot_id": ts.id, "displace_ids": [maths_6b.id, francais_6a.id],
        "values": {"id": maths_6a.id, "teacher_ids": [prof_a.id, prof_b.id], "is_co_teaching": True,
                   "forbid_break_overlap": True, "timeslot_id": ts2.id, "display_name": "ignoré"},
    })
    assert response.status_code == 200, response.text
    db_session.expire_all()
    saved = db_session.get(Course, maths_6a.id)
    assert (saved.timeslot_id, saved.is_co_teaching, saved.forbid_break_overlap) == (ts.id, True, True)
    assert {t.id for t in saved.teachers} == {prof_a.id, prof_b.id}
    assert db_session.get(Course, maths_6b.id).timeslot_id is None
    assert db_session.get(Course, francais_6a.id).timeslot_id is None
    by_id = {c["id"]: c for c in response.json()["courses"]}
    assert by_id[maths_6a.id]["is_co_teaching"] is True


def test_place_displacing_with_a_refused_form_value_writes_nothing(db_session: Session):
    """Tout ou rien : une valeur de la fiche refusée — mal formée (422, champ par champ comme le
    PATCH) ou par une règle du modèle (`@constrains`, 400) — et ni la fiche, ni la place, ni le
    retrait des cours gênants ne sont enregistrés."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    kwargs = {"timeslot_id": ts.id, "displace_ids": [maths_6b.id, francais_6a.id]}

    malformed = _call_course(client, maths_6a.id, "place_displacing", {**kwargs, "values": {"is_co_teaching": True, "duration_minutes": "beaucoup"}})
    assert malformed.status_code == 422, malformed.text
    body = malformed.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert [f["field"] for f in body["details"]["fields"]] == ["duration_minutes"]
    assert body["details"]["fields"][0]["label"] == "Durée"

    refused = _call_course(client, maths_6a.id, "place_displacing", {**kwargs, "values": {"is_co_teaching": True, "duration_minutes": 7}})
    assert refused.status_code == 400, refused.text
    assert refused.json()["code"] == "VALIDATION_ERROR"
    assert "multiple" in refused.json()["message"]

    db_session.expire_all()
    course = db_session.get(Course, maths_6a.id)
    assert (course.timeslot_id, course.is_co_teaching, course.duration_minutes) == (None, False, 60)
    assert db_session.get(Course, maths_6b.id).timeslot_id == ts.id
    assert db_session.get(Course, francais_6a.id).timeslot_id == ts.id


def test_place_displacing_with_form_values_needs_the_write_right(db_session: Session):
    """Droits : un lecteur ne peut ni placer ni écrire la fiche par ce chemin (403, rien d'écrit)."""
    from fastapi import Depends

    from backend.app.core.models.access import IrModelAccess, ResGroup
    from backend.app.core.models.user import User

    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    reader = User.create(db_session, {"first_name": "Lecteur", "last_name": "Fiche", "email": None})
    group = ResGroup.create(db_session, {"name": "Lecture des cours (fiche)"})
    group.update(db_session, {"user_ids": [reader.id]})
    IrModelAccess.create(db_session, {"model": "courses", "group_id": group.id, "perm_read": True, "perm_write": False})
    db_session.commit()

    def as_reader(db=Depends(get_db)):
        db.skolastix_user_id = reader.id
        return db.get(User, reader.id)

    app.dependency_overrides[current_db_user] = as_reader
    try:
        response = _call_course(client, maths_6a.id, "place_displacing", {
            "timeslot_id": ts.id, "displace_ids": [maths_6b.id, francais_6a.id], "values": {"is_co_teaching": True},
        })
    finally:
        app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    assert response.status_code == 403, response.text
    db_session.expire_all()
    assert db_session.get(Course, maths_6a.id).is_co_teaching is False
    assert db_session.get(Course, maths_6b.id).timeslot_id == ts.id


def test_generic_patch_gives_the_same_conflict_as_the_grid(db_session: Session):
    """Audit SEP-6 point 4 : un même chevauchement donne la même erreur par la fiche du cours (PATCH
    générique) que par la grille — 409 `PLACEMENT_CONFLICT`, cours gênants et place demandée — pour
    que l'interface ouvre la même fenêtre de conflit."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = client.patch(f"/api/generic/courses/{maths_6a.id}", json={"timeslot_id": ts.id})
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["code"] == "PLACEMENT_CONFLICT" and body["detail"] == body["message"]
    assert {c["course_id"] for c in body["details"]["conflicts"]} == {maths_6b.id, francais_6a.id}
    assert body["details"]["course"]["id"] == maths_6a.id and body["details"]["course"]["timeslot_id"] == ts.id
    db_session.expire_all()
    assert db_session.get(Course, maths_6a.id).timeslot_id is None


def test_conflict_of_a_course_being_created_gives_no_place_to_retry(db_session: Session):
    """Cours créé avec un créneau déjà pris : 409 avec les cours gênants, mais sans `details.course`
    — le cours n'existe pas une fois la création annulée, la fenêtre ne peut pas le placer."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = client.post("/api/generic/courses", json={
        "subject_id": maths_6a.subject_id, "school_id": maths_6a.school_id, "teacher_ids": [prof_a.id], "timeslot_id": ts.id,
    })
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "PLACEMENT_CONFLICT"
    assert "course" not in response.json()["details"]


def test_placement_method_needs_the_write_right(db_session: Session):
    """Méthode appelée par le mécanisme générique : `@requires_access("write")` refuse un lecteur."""
    from backend.app.core.models.access import IrModelAccess, ResGroup
    from backend.app.core.models.user import User

    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    reader = User.create(db_session, {"first_name": "Lecteur", "last_name": "Seul", "email": None})
    group = ResGroup.create(db_session, {"name": "Lecture des cours"})
    group.update(db_session, {"user_ids": [reader.id]})
    IrModelAccess.create(db_session, {"model": "courses", "group_id": group.id, "perm_read": True, "perm_write": False})
    db_session.commit()
    from fastapi import Depends

    def as_reader(db=Depends(get_db)):
        db.skolastix_user_id = reader.id
        return db.get(User, reader.id)

    app.dependency_overrides[current_db_user] = as_reader
    try:
        response = _place(client, maths_6a.id, {"timeslot_id": ts2.id})
    finally:
        app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    assert response.status_code == 403, response.text
    db_session.expire_all()
    assert db_session.get(Course, maths_6a.id).timeslot_id is None


def test_swap_courses_exchanges_their_places(db_session: Session):
    """« Échanger les deux cours » : le cours déposé prend la place visée, le cours gênant prend
    l'ancienne place du cours déposé."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    francais_6a._via_crud_mixin_update = True
    francais_6a.timeslot_id = None
    db_session.commit()
    assert _place(client, maths_6a.id, {"timeslot_id": ts2.id}).status_code == 200
    response = _call_course(client, maths_6a.id, "swap_with", {"other_id": maths_6b.id, "timeslot_id": ts.id})
    assert response.status_code == 200, response.text
    placed = {c["id"]: c["timeslot_id"] for c in response.json()["courses"]}
    assert placed == {maths_6a.id: ts.id, maths_6b.id: ts2.id}


def test_restore_places_undoes_a_swap_in_one_go(db_session: Session):
    """« Annuler » d'un échange : les deux cours reprennent leurs places d'avant, en une transaction
    (une par une, la première remise chevaucherait l'autre)."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    francais_6a._via_crud_mixin_update = True
    francais_6a.timeslot_id = None
    db_session.commit()
    assert _place(client, maths_6a.id, {"timeslot_id": ts2.id}).status_code == 200
    before = [{"id": c.id, "timeslot_id": t, "week_type": "W", "duration_minutes": c.duration_minutes}
              for c, t in ((maths_6a, ts2.id), (maths_6b, ts.id))]
    assert _call_course(client, maths_6a.id, "swap_with", {"other_id": maths_6b.id, "timeslot_id": ts.id}).status_code == 200
    one_by_one = _place(client, maths_6a.id, {"timeslot_id": ts2.id})
    assert one_by_one.status_code == 409
    response = _call_courses(client, "restore_places", {"places": before})
    assert response.status_code == 200, response.text
    placed = {c["id"]: c["timeslot_id"] for c in response.json()["courses"]}
    assert placed == {maths_6a.id: ts2.id, maths_6b.id: ts.id}


def test_restore_places_refuses_a_conflict_and_keeps_everything(db_session: Session):
    """La grille a changé depuis le geste : rien n'est remis, la réponse 409 liste ce qui gêne."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    response = _call_courses(client, "restore_places", {"places": [
        {"id": maths_6a.id, "timeslot_id": ts.id, "week_type": "W", "duration_minutes": maths_6a.duration_minutes},
    ]})
    assert response.status_code == 409
    assert response.json()["details"]["conflicts"]
    db_session.expire_all()
    assert db_session.get(Course, maths_6a.id).timeslot_id is None


def test_student_timetable_for_the_viewer(db_session: Session):
    """Filtre « Élèves » du visualiseur : la méthode de lecture `timetable` de l'élève, appelée par le
    mécanisme générique (décision n° 13 du suivi de l'audit d'architecture), rend l'élève, la date
    retenue et les morceaux de son emploi du temps effectif posés sur les créneaux ; élève inconnu :
    404 `NOT_FOUND` ; l'ancienne route `GET /api/timetable/students/{id}/timetable` n'existe plus."""
    from backend.app.modules.base_school.models.student import Student
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    d5c = Division(code="DIV_ST5C", name="5C", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=4, minutes_from_midnight=540)
    for obj in (d5c, ts):
        obj._via_crud_mixin_create = True
    db_session.add_all([d5c, ts])
    db_session.commit()
    course = Course(subject_id=subject.id, divisions=[d5c], timeslot_id=ts.id, duration_minutes=60, school_id=school.id)
    from backend.app.modules.base_school.models.mef import Mef
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    grade = RefGrade(name="5EME_ST")
    grade._via_crud_mixin_create = True
    db_session.add(grade)
    db_session.commit()
    mef = Mef(school_id=school.id, code_national="MEF5ST", name="5e", ref_grade_id=grade.id)
    mef._via_crud_mixin_create = True
    db_session.add(mef)
    db_session.commit()
    student = Student(first_name="Zoé", last_name="Blanc", division_id=d5c.id, mef_id=mef.id)
    for obj in (course, student):
        obj._via_crud_mixin_create = True
    db_session.add_all([course, student])
    db_session.commit()
    response = client.post(f"/api/generic/students/{student.id}/call/timetable", json={})
    assert response.status_code == 200, response.text
    body = response.json()
    from backend.app.modules.timetable_base.models.student_timetable import timetable_date
    assert set(body) == {"date", "student", "fragments"}
    assert body["date"] == timetable_date(db_session).isoformat()
    assert body["student"] == {"id": student.id, "name": student.display_name, "division": d5c.display_name, "groups": []}
    assert [(f["course_id"], f["timeslot_id"], f["duration_minutes"], f["partial"]) for f in body["fragments"]] == [
        (course.id, ts.id, 60, False),
    ]
    assert set(body["fragments"][0]) == {"course_id", "timeslot_id", "day_of_week", "start", "duration_minutes", "week_type", "kind", "partial"}
    missing = client.post("/api/generic/students/999999/call/timetable", json={})
    assert missing.status_code == 404
    assert missing.json()["code"] == "NOT_FOUND"
    assert client.get(f"/api/timetable/students/{student.id}/timetable").status_code == 404


def test_swap_weeks_exchanges_a_and_b_in_one_go(db_session: Session):
    """« Inverser A et B » : SVT en A et physique en B, au même créneau pour la même classe,
    échangent leurs semaines — impossible une par une (les deux en A d'abord : chevauchement)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    d5b = Division(code="DIV_W5B", name="5B", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=3, minutes_from_midnight=600)
    for obj in (d5b, ts):
        obj._via_crud_mixin_create = True
    db_session.add_all([d5b, ts])
    db_session.commit()
    svt = Course(subject_id=subject.id, divisions=[d5b], timeslot_id=ts.id, week_type="A", school_id=school.id)
    phys = Course(subject_id=subject.id, divisions=[d5b], timeslot_id=ts.id, week_type="B", school_id=school.id)
    for obj in (svt, phys):
        obj._via_crud_mixin_create = True
    db_session.add_all([svt, phys])
    db_session.commit()
    one_by_one = _place(client, svt.id, {"week_type": "B"})
    assert one_by_one.status_code in (400, 409)
    response = _call_courses(client, "swap_weeks", {"course_ids": [svt.id, phys.id]})
    assert response.status_code == 200, response.text
    weeks = {c["id"]: (c["week_type"], c["timeslot_id"]) for c in response.json()["courses"]}
    assert weeks == {svt.id: ("B", ts.id), phys.id: ("A", ts.id)}


def test_update_course_duration_from_the_grid(db_session: Session):
    """Bord bas du cours tiré sur la grille : la durée passe par la route de placement, avec le
    même contrôle de chevauchement (409 et liste des cours gênants)."""
    ts, ts2, prof_a, d6a, maths_6b, francais_6a, maths_6a = _conflict_setup(db_session)
    francais_6a._via_crud_mixin_update = True
    francais_6a.timeslot_id = None
    db_session.commit()
    ok = _place(client, maths_6b.id, {"duration_minutes": 90})
    assert ok.status_code == 200, ok.text
    assert ok.json()["courses"][0]["duration_minutes"] == 90
    assert _place(client, maths_6a.id, {"timeslot_id": ts2.id}).status_code == 200
    # maths_6a (Prof A) à ts2 = 10h ; maths_6b (Prof A) de 8h : l'allonger à 3 h heurte maths_6a.
    blocked = _place(client, maths_6b.id, {"duration_minutes": 180})
    assert blocked.status_code == 409
    assert {c["course_id"] for c in blocked.json()["details"]["conflicts"]} >= {maths_6a.id}


def test_course_placement_respects_pin(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    t = Teacher(code="PROF_A", first_name="Prof", last_name="A", school_id=school.id)
    c1 = Classroom(code="SALLE_1", name="Salle 1", capacity=30, school_id=school.id)
    d1 = Division(code="DIV_6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    d2 = Division(code="DIV_6B", name="6B", student_count=25, color="#CCCCCC", school_id=school.id)
    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)

    t._via_crud_mixin_create = True
    c1._via_crud_mixin_create = True
    d1._via_crud_mixin_create = True
    d2._via_crud_mixin_create = True
    ts1._via_crud_mixin_create = True
    ts2._via_crud_mixin_create = True
    db_session.add_all([t, c1, d1, d2, ts1, ts2])
    db_session.commit()

    # Le cours 1 est verrouillé (pinned) sur ts1, avec une exigence de salle précise (jamais
    # touchée par COURSE_PLACEMENT, qui ne résout que timeslot/week_type — voir plan salles §2).
    req1 = CourseClassroomRequirement(classroom_id=c1.id, quantity=1)
    req1._via_crud_mixin_create = True
    course1 = Course(subject_id=subject.id, teachers=[t], divisions=[d1], timeslot_id=ts1.id, classroom_requirements=[req1], is_pinned=True, school_id=school.id, duration_minutes=30)
    # Le cours 2 est libre
    course2 = Course(subject_id=subject.id, teachers=[t], divisions=[d2], school_id=school.id, duration_minutes=30)

    course1._via_crud_mixin_create = True
    course2._via_crud_mixin_create = True
    db_session.add_all([course1, course2])
    db_session.commit()

    mock_start_course_placement(slug=DEFAULT_DB_NAME)

    # Vérifier que le cours 1 n'a pas été déplacé par le solveur
    db_session.refresh(course1)
    db_session.refresh(course2)

    assert course1.timeslot_id == ts1.id
    # Jamais résolu ni écrit par COURSE_PLACEMENT — reste simplement tel qu'en base avant l'appel.
    assert (course1.classroom_requirements[0].classroom_id if course1.classroom_requirements else None) == c1.id
    assert course1.is_pinned is True

    # Le cours 2 a dû être planifié sur ts2 puisqu'il y a conflit enseignant sur ts1
    assert course2.timeslot_id == ts2.id


def test_preferences_crud(db_session: Session):
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    # 1. Créer une préférence
    pref_payload = {
        "resource_type": "Teacher",
        "resource_id": 999,
        "timeslot_id": ts.id,
        "preference_level": "Preferred"
    }
    response = client.post("/api/generic/resource_preferences", json=pref_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["preference_level"] == "Preferred"
    pref_id = data["id"]

    # 2. Lire les préférences
    response = client.get("/api/generic/resource_preferences?resource_type=Teacher&resource_id=999")
    assert response.status_code == 200
    res_data = response.json()
    prefs = res_data["items"]
    assert len(prefs) == 1
    assert prefs[0]["preference_level"] == "Preferred"
    assert prefs[0]["id"] == pref_id

    # 3. Supprimer (Mise au niveau Neutral)
    pref_payload["preference_level"] = "Neutral"
    response = client.post("/api/generic/resource_preferences", json=pref_payload)
    assert response.status_code == 200
    data_neutral = response.json()
    assert data_neutral["status"] == "purged"

    # 4. Vérifier la suppression
    response = client.get("/api/generic/resource_preferences?resource_type=Teacher&resource_id=999")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 0


def test_preferences_split_logic(db_session: Session):
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    # 1. Créer une préférence W (Preferred)
    response = client.post("/api/generic/resource_preferences", json={
        "resource_type": "Teacher",
        "resource_id": 888,
        "timeslot_id": ts.id,
        "preference_level": "Preferred",
        "week_type": "W"
    })
    assert response.status_code == 200

    # 2. Créer une préférence spécifique pour la semaine A (Unsuited)
    response = client.post("/api/generic/resource_preferences", json={
        "resource_type": "Teacher",
        "resource_id": 888,
        "timeslot_id": ts.id,
        "preference_level": "Unsuited",
        "week_type": "A"
    })
    assert response.status_code == 200

    # 3. Vérifier qu'il y a désormais deux préférences distinctes en base :
    #    - une préférence A (Unsuited)
    #    - une préférence B (Preferred), générée par la scission de W
    response = client.get("/api/generic/resource_preferences?resource_type=Teacher&resource_id=888")
    assert response.status_code == 200
    prefs = response.json()["items"]
    assert len(prefs) == 2
    
    pref_a = next(p for p in prefs if p["week_type"] == "A")
    pref_b = next(p for p in prefs if p["week_type"] == "B")
    
    assert pref_a["preference_level"] == "Unsuited"
    assert pref_b["preference_level"] == "Preferred"


def test_preferences_period_split_logic(db_session: Session):
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.base_school.models.period import Period
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    from datetime import date

    school = db_session.query(School).first()
    
    # 1. Créer le type de période et les périodes
    pt = PeriodType(name="Trimestres")
    pt._via_crud_mixin_create = True
    db_session.add(pt)
    db_session.commit()
    
    p1 = Period(school_id=school.id, period_type_id=pt.id, code="T1", name="Trimestre 1", start_date=date(2026, 9, 1), end_date=date(2026, 12, 1))
    p2 = Period(school_id=school.id, period_type_id=pt.id, code="T2", name="Trimestre 2", start_date=date(2026, 12, 2), end_date=date(2027, 3, 1))
    p1._via_crud_mixin_create = True
    p2._via_crud_mixin_create = True
    db_session.add_all([p1, p2])
    db_session.commit()

    teacher = Teacher(code="TESTPER", first_name="Prof", last_name="Test", school_id=school.id)
    teacher._via_crud_mixin_create = True
    db_session.add(teacher)
    
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    # 1. Créer une préférence annuelle
    response = client.post("/api/generic/resource_preferences", json={
        "resource_type": "Teacher",
        "resource_id": teacher.id,
        "timeslot_id": ts.id,
        "preference_level": "Preferred",
        "week_type": "W"
    })
    assert response.status_code == 200

    # 2. Créer une préférence spécifique pour la période p1 (Unsuited)
    response = client.post("/api/generic/resource_preferences", json={
        "resource_type": "Teacher",
        "resource_id": teacher.id,
        "timeslot_id": ts.id,
        "preference_level": "Unsuited",
        "week_type": "W",
        "period_ids": [p1.id]
    })
    assert response.status_code == 200

    # 3. Vérifier la scission
    response = client.get(f"/api/generic/resource_preferences?resource_type=Teacher&resource_id={teacher.id}&timeslot_id={ts.id}")
    assert response.status_code == 200
    prefs = response.json()["items"]
    
    assert len(prefs) == 2
    pref_p1 = next(p for p in prefs if p1.id in p["period_ids"])
    pref_p2 = next(p for p in prefs if p2.id in p["period_ids"])
    
    assert pref_p1["preference_level"] == "Unsuited"
    assert pref_p2["preference_level"] == "Preferred"




def test_course_week_alternation_conflicts(db_session: Session):
    """
    Test the manual placement validation rules regarding week_type (A, B, W)
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    teacher = Teacher(code="T1", first_name="John", last_name="Doe", school_id=school.id)
    teacher._via_crud_mixin_create = True
    db_session.add(teacher)
    db_session.commit()
    
    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts2._via_crud_mixin_create = True
    db_session.add_all([ts, ts2])
    db_session.commit()

    # 1. Create a course in week A on timeslot ts
    c1 = Course(subject_id=subject.id, school_id=school.id, teachers=[teacher], week_type="A", timeslot_id=ts.id)
    c1._via_crud_mixin_create = True
    db_session.add(c1)
    db_session.commit()

    # 2. Try to put a new course on week A with the same teacher -> Conflict
    c2 = Course(subject_id=subject.id, school_id=school.id, teachers=[teacher], week_type="A")
    c2._via_crud_mixin_create = True
    db_session.add(c2)
    db_session.commit()

    response = _place(client, c2.id, {"timeslot_id": ts.id})
    assert response.status_code == 409
    assert "occupé" in response.json()["detail"]

    # 3. Try to put a new course on week W with the same teacher -> Conflict (W overlaps A)
    c3 = Course(subject_id=subject.id, school_id=school.id, teachers=[teacher], week_type="W")
    c3._via_crud_mixin_create = True
    db_session.add(c3)
    db_session.commit()

    response = _place(client, c3.id, {"timeslot_id": ts.id})
    assert response.status_code == 409
    
    # 4. Try to put a new course on week B with the same teacher -> Success (A and B alternate)
    c4 = Course(subject_id=subject.id, school_id=school.id, teachers=[teacher], week_type="B")
    c4._via_crud_mixin_create = True
    db_session.add(c4)
    db_session.commit()

    response = _place(client, c4.id, {"timeslot_id": ts.id})
    assert response.status_code == 200


def test_pinned_course_cannot_be_moved_manually(db_session: Session):
    """
    Un cours épinglé (is_pinned=True) ne peut pas être déplacé manuellement (créneau, salle ou
    semaine) — miroir de la garde déjà appliquée par le solveur (@PlanningPin), qui ne couvrait
    jusqu'ici que le placement automatique (voir attribution_week_type_auto.md, Échange 4/5).
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    classroom1 = Classroom(code="C1", name="Salle 1", school_id=school.id, capacity=30)
    classroom1._via_crud_mixin_create = True
    classroom2 = Classroom(code="C2", name="Salle 2", school_id=school.id, capacity=30)
    classroom2._via_crud_mixin_create = True
    db_session.add_all([classroom1, classroom2])
    db_session.commit()

    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts1._via_crud_mixin_create = True
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts2._via_crud_mixin_create = True
    # Créneau de fin de journée supplémentaire : validate_placement_conflicts refuse tout
    # placement qui déborderait de la grille (dernier minutes_from_midnight + pas standard) —
    # sans lui, placer un cours de 60 min sur ts2 déborderait, indépendamment de l'épinglage.
    ts_end = Timeslot(day_of_week=1, minutes_from_midnight=600)
    ts_end._via_crud_mixin_create = True
    db_session.add_all([ts1, ts2, ts_end])
    db_session.commit()

    req1 = CourseClassroomRequirement(classroom_id=classroom1.id, quantity=1)
    req1._via_crud_mixin_create = True
    course = Course(
        subject_id=subject.id, school_id=school.id, week_type="A",
        timeslot_id=ts1.id, classroom_requirements=[req1], is_pinned=True,
    )
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    # Créneau : refusé tant que le cours reste épinglé.
    response = _place(client, course.id, {"timeslot_id": ts2.id})
    assert response.status_code == 400
    assert "épinglé" in response.json()["detail"]
    db_session.refresh(course)
    assert course.timeslot_id == ts1.id

    # Salle : refusé tant que le cours reste épinglé.
    response = _place(client, course.id, {"classroom_requirement_ids": [{"classroom_id": classroom2.id, "quantity": 1}]})
    assert response.status_code == 400
    db_session.refresh(course)
    assert [r.classroom_id for r in course.classroom_requirements] == [classroom1.id]

    # Semaine (via le CRUD générique — PATCH —, comme depuis la fiche du cours ; voir
    # attribution_week_type_auto.md) : refusé tant que le cours reste épinglé.
    response = client.patch(f"/api/generic/courses/{course.id}", json={"week_type": "B"})
    assert response.status_code == 400
    assert "épinglé" in response.json()["detail"]
    db_session.refresh(course)
    assert course.week_type.value == "A"

    # Renvoyer le MÊME créneau (cas de la simple bascule du pin via CourseCard.vue) reste autorisé.
    response = _place(client, course.id, {"timeslot_id": ts1.id, "is_pinned": True})
    assert response.status_code == 200

    # Déverrouiller ET déplacer dans le même appel reste autorisé.
    response = _place(client, course.id, {"timeslot_id": ts2.id, "is_pinned": False})
    assert response.status_code == 200
    db_session.refresh(course)
    assert course.timeslot_id == ts2.id
    assert course.is_pinned is False


def test_course_complex_offset_propagation(db_session: Session):
    """
    Vérifie la propagation du décalage (offset) lors du déplacement d'un cours complexe
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    # Création de 5 créneaux successifs (Lundi 8h, 8h30, 9h, 9h30, 10h)
    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=510)
    ts3 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts4 = Timeslot(day_of_week=1, minutes_from_midnight=570)
    ts5 = Timeslot(day_of_week=1, minutes_from_midnight=600)
    for ts in [ts1, ts2, ts3, ts4, ts5]:
        ts._via_crud_mixin_create = True
        db_session.add(ts)
    db_session.commit()

    # 1. Création du cours parent
    parent_course = Course(subject_id=subject.id, school_id=school.id, duration_minutes=120)
    parent_course._via_crud_mixin_create = True
    db_session.add(parent_course)
    db_session.commit()

    # 2. Création de deux enfants, l'un sans offset, l'autre avec offset = 1
    child1 = Course(subject_id=subject.id, school_id=school.id, parent_id=parent_course.id, parent_timeslot_offset=0)
    child1._via_crud_mixin_create = True
    db_session.add(child1)
    
    child2 = Course(subject_id=subject.id, school_id=school.id, parent_id=parent_course.id, parent_timeslot_offset=1)
    child2._via_crud_mixin_create = True
    db_session.add(child2)
    db_session.commit()

    # 3. Placement du parent sur ts1 (8h00)
    response = _place(client, parent_course.id, {"timeslot_id": ts1.id})
    print(response.json())
    assert response.status_code == 200
    
    db_session.refresh(child1)
    db_session.refresh(child2)
    # L'enfant 1 doit être sur ts1, l'enfant 2 sur ts2 (8h30) car offset = 1
    assert child1.timeslot_id == ts1.id
    assert child2.timeslot_id == ts2.id

    # 4. Déplacement du parent sur ts2 (8h30)
    response = _place(client, parent_course.id, {"timeslot_id": ts2.id})
    print(response.json())
    assert response.status_code == 200

    db_session.refresh(child1)
    db_session.refresh(child2)
    # L'enfant 1 doit avoir suivi sur ts2, l'enfant 2 doit avoir été propulsé sur ts3 (9h00)
    assert child1.timeslot_id == ts2.id
    assert child2.timeslot_id == ts3.id

def test_course_child_timeslot_recomputes_offset(db_session: Session):
    """Vérifie que la modification directe du timeslot d'un enfant recalcule son offset."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=510)
    ts_end = Timeslot(day_of_week=1, minutes_from_midnight=1020)
    for ts in [ts1, ts2, ts_end]:
        ts._via_crud_mixin_create = True
        db_session.add(ts)
    db_session.commit()

    parent = Course(subject_id=subject.id, school_id=school.id, duration_minutes=60, is_composed=True)
    parent._via_crud_mixin_create = True
    db_session.add(parent)
    db_session.commit()

    # Placement du parent
    parent.update(db_session, {"timeslot_id": ts1.id})

    # Création de l'enfant (sera initialement sur le même créneau que le parent car offset par défaut = 0)
    child = Course.create(db_session, {
        "parent_id": parent.id,
        "subject_id": subject.id,
        "school_id": school.id,
        "duration_minutes": 30
    })
    
    assert child.timeslot_id == ts1.id
    assert child.parent_timeslot_offset == 0
    
    # Modification manuelle du créneau de l'enfant vers ts2 (offset devrait passer à 1)
    child.update(db_session, {"timeslot_id": ts2.id})
    
    # L'offset doit avoir été automatiquement calculé à 1
    assert child.parent_timeslot_offset == 1
    assert child.timeslot_id == ts2.id

def test_course_child_timeslot_raises_error_if_parent_unplaced(db_session: Session):
    """Vérifie qu'il est interdit d'assigner un créneau à un enfant si le parent n'en a pas."""
    import pytest
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts1._via_crud_mixin_create = True
    db_session.add(ts1)
    db_session.commit()

    parent = Course(subject_id=subject.id, school_id=school.id, duration_minutes=60, is_composed=True)
    parent._via_crud_mixin_create = True
    db_session.add(parent)
    db_session.commit()

    child = Course.create(db_session, {
        "parent_id": parent.id,
        "subject_id": subject.id,
        "school_id": school.id,
        "duration_minutes": 30
    })
    
    # Tenter d'assigner un créneau à l'enfant doit lever une erreur (le parent n'est pas placé)
    with pytest.raises(ValueError) as exc:
        child.update(db_session, {"timeslot_id": ts1.id})
        
    assert "pas encore planifié" in str(exc.value)

def test_course_status_calculation(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    teacher1 = Teacher(code="T1", first_name="Prof", last_name="One", school_id=school.id)
    teacher1._via_crud_mixin_create = True
    
    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts1._via_crud_mixin_create = True
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts2._via_crud_mixin_create = True
    
    db_session.add_all([teacher1, ts1, ts2])
    db_session.commit()
    
    # 1. Simple course - UNPLACED
    c1 = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "teachers": [teacher1]
    })
    db_session.commit()
    assert c1.status == "UNPLACED"
    assert c1.decomposition_status is None
    
    # 2. Simple course - PLACED
    c1.update(db_session, {"timeslot_id": ts1.id})
    db_session.commit()
    assert c1.status == "PLACED"
    assert c1.decomposition_status is None
    
    # 4. Composed Course - UNPLACED / UNVENTILATED (no children)
    parent = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "is_composed": True,
        "teachers": [teacher1]
    })
    db_session.commit()
    assert parent.status == "UNPLACED"
    assert parent.decomposition_status == "UNVENTILATED"
    
    # 5. Composed Course - UNPLACED / PARTIALLY_VENTILATED
    child = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "parent_id": parent.id,
        "teachers": []
    })
    db_session.commit()
    assert parent.status == "UNPLACED"
    assert parent.decomposition_status == "PARTIALLY_VENTILATED"
    
    # 6. Composed Course - PLACED / FULLY_VENTILATED
    c1.update(db_session, {"timeslot_id": None})
    db_session.commit()
    
    child.update(db_session, {"teachers": [teacher1]})
    db_session.commit()
    
    parent.update(db_session, {"timeslot_id": ts1.id})
    db_session.commit()
    
    assert parent.status == "PLACED"
    assert parent.decomposition_status == "FULLY_VENTILATED"


def test_course_underventilated_resource_ids(db_session: Session):
    """
    underventilated_resource_ids (recalculé au même endroit que decomposition_status, voir
    Course._missing_resource_ids_by_type) doit lister, par type de ressource, les IDs présents
    sur le cours composé mais absents de TOUS ses enfants.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    division = Division.create(db_session, {"code": "DIV_UV", "name": "UV", "student_count": 25, "color": "#CCCCCC", "school_id": school.id})
    teacher1 = Teacher.create(db_session, {"code": "T_UV1", "first_name": "Prof", "last_name": "UV1", "school_id": school.id})
    teacher2 = Teacher.create(db_session, {"code": "T_UV2", "first_name": "Prof", "last_name": "UV2", "school_id": school.id})

    # Cours simple (non composé) : jamais de valeur.
    simple = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "teacher_ids": [teacher1.id]})
    assert simple.underventilated_resource_ids is None

    # Composé sans enfant (UNVENTILATED) : jamais de valeur non plus.
    parent = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "is_composed": True,
        "teacher_ids": [teacher1.id, teacher2.id], "division_ids": [division.id],
    })
    assert parent.decomposition_status == "UNVENTILATED"
    assert parent.underventilated_resource_ids is None

    # Enfant ne reprenant qu'un seul des deux enseignants et pas la division : les deux types
    # apparaissent dans le dict, teacher_ids ne liste que l'enseignant manquant.
    child = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "parent_id": parent.id,
        "teacher_ids": [teacher1.id],
    })
    assert parent.decomposition_status == "PARTIALLY_VENTILATED"
    assert parent.underventilated_resource_ids == {
        "teacher_ids": [teacher2.id],
        "division_ids": [division.id],
    }

    # Une fois l'enfant complété, le dict redevient vide (None), cohérent avec FULLY_VENTILATED.
    child.update(db_session, {"teacher_ids": [teacher1.id, teacher2.id], "division_ids": [division.id]})
    assert parent.decomposition_status == "FULLY_VENTILATED"
    assert parent.underventilated_resource_ids is None


def test_generic_update_endpoint_persists_late_recompute(db_session: Session):
    """
    Régression : make_update_endpoint (generic.py) appelait db.refresh(updated_item) sans
    db.flush() préalable. Session.refresh() DISCARDE tout changement d'attribut non flushé — or
    Course.update() modifie encore self APRÈS le dernier flush interne à CRUDMixin.update()
    (recompute_status(), appelé en toute fin de Course.update()). Un appel PATCH sur un cours
    composé déjà FULLY_VENTILATED (donc SANS aucun champ ressource dans le payload — le
    recalcul de decomposition_status doit survivre à une modification qui ne le touche même
    pas directement) reproduisait la perte : la réponse HTTP ET la ligne persistée en base
    retombaient sur l'ancien decomposition_status ("UNVENTILATED", la valeur par défaut à la
    création) au lieu de "FULLY_VENTILATED". Ce test passe par le client HTTP (pas un appel
    Python direct à Course.update()) : c'est justement la seule voie qui exerçait le bug, un
    appel direct au modèle ne recréant pas le refresh() supplémentaire de l'endpoint.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_FLUSH", "first_name": "Prof", "last_name": "Flush", "school_id": school.id})

    parent = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "is_composed": True, "teacher_ids": [teacher.id],
    })
    child = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "teacher_ids": [teacher.id],
    })
    assert parent.decomposition_status == "FULLY_VENTILATED"
    db_session.commit()

    response = client.patch(f"/api/generic/courses/{parent.id}", json={"memo": "note sans rapport"})
    assert response.status_code == 200
    assert response.json()["decomposition_status"] == "FULLY_VENTILATED"

    db_session.expire_all()
    assert db_session.get(Course, parent.id).decomposition_status == "FULLY_VENTILATED"


def test_course_decomposition_status_ignores_children_placement(db_session: Session):
    """
    decomposition_status ne mesure que la ventilation des ressources (répartition parent ->
    enfants), pas le placement des enfants sur la grille : un cours composé peut donc être
    FULLY_VENTILATED alors qu'aucun de ses enfants n'a de timeslot_id (deux diagnostics
    volontairement découplés, voir Course.recompute_status).
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    # is_composed est purement dérivé de la présence d'enfants (_compute_is_composed, déclenché
    # sur 'children_ids') : le forcer explicitement dans les vals de création stocke la valeur
    # sans être recalculé, puisque 'children_ids' n'est pas une clé touchée par cette création.
    teacher1 = Teacher.create(db_session, {"code": "T_DECOMP1", "first_name": "Prof", "last_name": "Decomp1", "school_id": school.id})

    parent = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "is_composed": True, "teacher_ids": [teacher1.id],
    })
    assert parent.is_composed is True
    child = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "teacher_ids": [teacher1.id],
    })

    assert child.status == "UNPLACED"
    assert parent.decomposition_status == "FULLY_VENTILATED"


def test_course_parent_week_type_cascade(db_session: Session):
    """
    Vérifie que le week_type du cours parent se synchronise automatiquement 
    en fonction de l'alternance de ses enfants.
    """
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.preference import WeekType
    
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    # 1. Création du parent (par défaut 'W')
    parent = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "is_composed": True
    })
    db_session.commit()
    assert parent.week_type == WeekType.W
    
    # 2. Ajout d'un enfant en semaine A -> le parent doit devenir A
    child1 = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "parent_id": parent.id,
        "week_type": "A"
    })
    db_session.commit()
    
    # Rafraîchir le parent depuis la BD pour voir l'effet de la cascade
    db_session.refresh(parent)
    assert parent.week_type == WeekType.A
    
    # 3. Ajout d'un deuxième enfant en semaine B -> le parent doit devenir W (hybride)
    child2 = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "parent_id": parent.id,
        "week_type": "B"
    })
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type == WeekType.W
    
    # 4. Suppression de l'enfant 2 -> il ne reste que l'enfant 1 (A), le parent redevient A
    child2.delete(db_session)
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type == WeekType.A


def test_course_parent_week_type_cascade_pure_q_stays_q(db_session: Session):
    """
    Un parent dont TOUS les enfants sont Q (quinzaine à déterminer) reste lui-même Q — révisé à
    l'Échange 18/19 (voir attribution_week_type_auto.md) : auparavant, UN SEUL enfant encore Q
    suffisait à faire remonter le parent en Q, même mélangé à des enfants déjà résolus. Désormais
    seul un groupe intégralement Q remonte en Q (voir le test suivant pour le cas mixte).
    """
    from backend.app.modules.timetable_base.models.course import Course

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    parent = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "is_composed": True})
    db_session.commit()

    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "Q"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "Q"

    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "Q"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "Q"  # toujours 100% Q -> reste Q


def test_course_parent_week_type_cascade_mixed_with_q_becomes_q(db_session: Session):
    """
    Un parent avec un enfant déjà résolu (A) et un autre encore Q reste Q, pas W : ce mélange
    est traité comme "en attente de résolution" au niveau du parent, pas comme un conflit — le
    solveur (ou un placement manuel) pourra alors choisir A ou B pour tout le groupe et reporter
    ce choix à tous les enfants, y compris ceux déjà résolus dans l'état précédent.
    Chaque enfant garde individuellement sa vraie valeur (A et Q) tant que rien ne le résout.
    """
    from backend.app.modules.timetable_base.models.course import Course

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    parent = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "is_composed": True})
    db_session.commit()

    child_a = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "A"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "A"

    child_q = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "Q"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "Q"  # mélange A+Q -> Q, pas un conflit

    # Les enfants gardent individuellement leur propre valeur tant que le parent n'est pas résolu.
    db_session.refresh(child_a)
    db_session.refresh(child_q)
    assert child_a.week_type.value == "A"
    assert child_q.week_type.value == "Q"

    # Symétrique : un enfant B mélangé à un enfant Q donne aussi Q.
    parent2 = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "is_composed": True})
    db_session.commit()
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent2.id, "week_type": "B"})
    db_session.commit()
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent2.id, "week_type": "Q"})
    db_session.commit()
    db_session.refresh(parent2)
    assert parent2.week_type.value == "Q"


def test_course_parent_week_type_cascade_real_ab_conflict_becomes_w(db_session: Session):
    """
    Seul un vrai conflit — un enfant A ET un enfant B déjà tous deux présents — remonte le
    parent en W, que ce mélange inclue ou non des enfants encore Q : contrairement au mélange
    A+Q ou B+Q (test précédent), il n'y a ici plus une seule lettre vers laquelle le groupe
    pourrait converger, donc aucune résolution automatique n'est possible.
    """
    from backend.app.modules.timetable_base.models.course import Course

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    parent = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "is_composed": True})
    db_session.commit()
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "A"})
    db_session.commit()
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "B"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "W"

    # Ajouter un enfant Q par-dessus un conflit A/B déjà présent ne change rien : toujours W.
    Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "Q"})
    db_session.commit()
    db_session.refresh(parent)
    assert parent.week_type.value == "W"


def test_course_composed_placed_rejects_new_or_updated_q_child(db_session: Session):
    """
    Limite assumée (voir spec.md, Course.week_type) : un cours composé déjà placé ne peut pas
    recevoir un nouvel enfant Q, ni voir un enfant existant repasser à Q. Le parent placé
    cascade son timeslot_id à chacun de ses enfants (_sync_vals_from_parent) — un enfant Q
    porterait donc, comme n'importe quel autre cours, un timeslot_id renseigné en même temps
    qu'un week_type=Q, ce que la règle générale (BR ci-dessus) rejette déjà pour tout Course,
    sans code dédié aux cours composés.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    ts = Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    db_session.commit()

    parent = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "duration_minutes": 30, "is_composed": True,
    })
    db_session.commit()
    child = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 30, "parent_id": parent.id, "week_type": "A"})
    db_session.commit()

    parent.update(db_session, {"timeslot_id": ts.id})
    db_session.commit()
    db_session.refresh(child)
    assert child.timeslot_id == ts.id  # cascadé depuis le parent placé

    # Ajouter un nouvel enfant Q au parent déjà placé est rejeté.
    with pytest.raises(ValueError):
        Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "parent_id": parent.id, "week_type": "Q"})
    db_session.rollback()

    # Repasser l'enfant existant à Q est également rejeté (il porte déjà le timeslot cascadé).
    child = db_session.get(Course, child.id)
    with pytest.raises(ValueError):
        child.update(db_session, {"week_type": "Q"})
    db_session.rollback()


def test_course_week_type_q_cannot_be_placed(db_session: Session):
    """
    Un cours en week_type=Q ne peut jamais être placé sur la grille (timeslot_id) — ni à la
    création, ni en tentant de placer un cours déjà Q, ni en repassant en Q un cours déjà placé
    (les deux sens sont couverts par le même @constrains, voir attribution_week_type_auto.md).
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    ts_end = Timeslot(day_of_week=1, minutes_from_midnight=600)
    ts_end._via_crud_mixin_create = True
    db_session.add_all([ts, ts_end])
    db_session.commit()

    # Création directe avec Q + un créneau -> refusé.
    with pytest.raises(ValueError, match="quinzaine"):
        Course.create(db_session, {
            "subject_id": subject.id, "school_id": school.id, "duration_minutes": 60,
            "week_type": "Q", "timeslot_id": ts.id,
        })

    # Cours Q non placé -> autorisé.
    course = Course.create(db_session, {
        "subject_id": subject.id, "school_id": school.id, "duration_minutes": 60, "week_type": "Q",
    })
    db_session.commit()

    # Tentative de placement manuel via l'API pendant qu'il est encore Q -> refusé.
    response = _place(client, course.id, {"timeslot_id": ts.id})
    assert response.status_code == 400
    assert "quinzaine" in response.json()["detail"]

    # Une fois résolu en A, le placement fonctionne normalement.
    course.update(db_session, {"week_type": "A"})
    db_session.commit()
    response = _place(client, course.id, {"timeslot_id": ts.id})
    assert response.status_code == 200

    # Sens inverse : repasser en Q un cours déjà placé (sans toucher au créneau) est refusé —
    # via le CRUD générique (PATCH), week_type n'étant pas exposé sur cet endpoint dédié.
    response = client.patch(f"/api/generic/courses/{course.id}", json={"week_type": "Q"})
    assert response.status_code == 400
    assert "quinzaine" in response.json()["detail"]
    db_session.refresh(course)
    assert course.week_type.value == "A"
    assert course.timeslot_id == ts.id


def test_course_preference_rejects_non_w_week_type(db_session: Session):
    """
    Une préférence de type Course s'applique obligatoirement à toutes les semaines (W) — l'IHM
    dédiée (courses_preference_grid, onglet de la fiche Cours) masque déjà le sélecteur de semaine pour ce type de ressource ;
    ce test vérifie le garde-fou modèle pour toute autre voie d'écriture (voir
    attribution_week_type_auto.md, Échange 9).
    """
    from backend.app.modules.timetable_base.models.preference import ResourcePreference

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    course = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60})
    db_session.commit()

    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    # Création directe avec week_type='A' -> refusée.
    with pytest.raises(ValueError, match="toutes les semaines"):
        ResourcePreference.create(db_session, {
            "resource_type": "Course", "resource_id": course.id, "timeslot_id": ts.id,
            "preference_level": "Unsuited", "week_type": "A",
        })

    # Préférence valide (W par défaut), puis tentative de bascule vers 'B' en update -> refusée.
    pref = ResourcePreference.create(db_session, {
        "resource_type": "Course", "resource_id": course.id, "timeslot_id": ts.id,
        "preference_level": "Unsuited",
    })
    db_session.commit()
    with pytest.raises(ValueError, match="toutes les semaines"):
        pref.update(db_session, {"week_type": "B"})


def test_course_preference_rejects_non_annual_period(db_session: Session):
    """
    Une préférence de type Course s'applique obligatoirement à l'année entière (aucune période
    associée) — même logique que le test précédent, pour la dimension période plutôt que semaine.
    """
    import datetime
    from backend.app.modules.timetable_base.models.preference import ResourcePreference
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.base_school.models.period import Period

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    course = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60})
    db_session.commit()

    ts = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    pt = PeriodType.create(db_session, {"name": "Trimestre"})
    period = Period.create(db_session, {
        "period_type_id": pt.id, "school_id": school.id, "code": "T1", "name": "T1",
        "start_date": datetime.date(2026, 9, 1), "end_date": datetime.date(2026, 12, 31),
    })
    db_session.commit()

    # Création directe avec une période associée -> refusée.
    with pytest.raises(ValueError, match="année entière"):
        ResourcePreference.create(db_session, {
            "resource_type": "Course", "resource_id": course.id, "timeslot_id": ts.id,
            "preference_level": "Unsuited", "period_ids": [period.id],
        })

    # Préférence valide (annuelle par défaut), puis tentative d'associer une période en update
    # -> refusée.
    pref = ResourcePreference.create(db_session, {
        "resource_type": "Course", "resource_id": course.id, "timeslot_id": ts.id,
        "preference_level": "Unsuited",
    })
    db_session.commit()
    with pytest.raises(ValueError, match="année entière"):
        pref.update(db_session, {"period_ids": [period.id]})


def test_course_week_type_w_cannot_become_a_or_b_via_placement(db_session: Session):
    """
    Ceinture et bretelles pour le split de colonnes A/B (Phase B, voir
    attribution_week_type_auto.md) : un cours 'Toutes les semaines' (W) ne peut pas basculer
    vers A/B au moment où on le place (timeslot_id + week_type dans le même appel) — mais reste
    libre de changer de semaine hors placement, et un cours A/B peut toujours basculer vers
    l'autre lors d'un déplacement.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=480)
    ts1._via_crud_mixin_create = True
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts2._via_crud_mixin_create = True
    ts_end = Timeslot(day_of_week=1, minutes_from_midnight=600)
    ts_end._via_crud_mixin_create = True
    db_session.add_all([ts1, ts2, ts_end])
    db_session.commit()

    # Placer un cours W en tentant de le faire basculer en A dans le même appel -> refusé.
    course = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60})
    db_session.commit()
    assert course.week_type.value == "W"

    response = _place(client, course.id, {"timeslot_id": ts1.id, "week_type": "A"})
    assert response.status_code == 400
    assert "Toutes les semaines" in response.json()["detail"]
    db_session.refresh(course)
    assert course.timeslot_id is None
    assert course.week_type.value == "W"

    # Le même cours peut être placé normalement (W inchangé).
    response = _place(client, course.id, {"timeslot_id": ts1.id})
    assert response.status_code == 200

    # Changer la semaine d'un cours W SANS toucher au créneau (hors placement) reste autorisé
    # (via le CRUD générique, week_type n'étant pas exposé seul sur cet endpoint dédié).
    other_course = Course.create(db_session, {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60})
    db_session.commit()
    response = client.patch(f"/api/generic/courses/{other_course.id}", json={"week_type": "A"})
    assert response.status_code == 200

    # Un cours déjà A peut basculer vers B en le déplaçant (A/B restent librement interchangeables).
    response = _place(client, other_course.id, {"timeslot_id": ts2.id, "week_type": "B"})
    assert response.status_code == 200
    db_session.refresh(other_course)
    assert other_course.week_type.value == "B"
    assert other_course.timeslot_id == ts2.id


def test_course_day_overflow_conflict(db_session: Session):
    """
    Vérifie qu'un cours ne peut pas déborder au-delà du dernier créneau de la journée.
    Par exemple, si le dernier créneau est à 17h30, on ne peut pas y placer un cours de 1h.
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher(code="T_OVERFLOW", first_name="Prof", last_name="Overflow", school_id=school.id)
    teacher._via_crud_mixin_create = True
    db_session.add(teacher)

    # On crée deux créneaux : l'avant-dernier et le dernier de la journée
    # Ex: 17h00 et 17h30.
    ts1 = Timeslot(day_of_week=1, minutes_from_midnight=1020)
    ts2 = Timeslot(day_of_week=1, minutes_from_midnight=1050) # Le tout dernier créneau
    ts1._via_crud_mixin_create = True
    ts2._via_crud_mixin_create = True
    db_session.add_all([ts1, ts2])
    db_session.commit()

    # Le débordement de fin de journée (Course.validate_placement_conflicts) est désormais lu sur
    # GridDaySettings (source d'autorité), pas re-dérivé du MAX des Timeslot déjà posés — sans
    # cette ligne, aucune heure de fermeture n'est configurée pour ce jour et la vérification est
    # silencieusement sautée.
    day_settings = GridDaySettings(day_of_week=1)
    day_settings._via_crud_mixin_create = True
    db_session.add(day_settings)
    db_session.commit()
    day_settings._via_crud_mixin_update = True
    day_settings.hour_day_start_minutes_after_midnight = 480
    day_settings.hour_day_end_minutes_after_midnight = 1080  # 18h00 : dernier créneau (1050) + 30 min
    db_session.commit()

    # Création d'un cours d'une heure (60 minutes), donc 2 blocs de 30 minutes.
    course = Course(
        subject_id=subject.id, 
        school_id=school.id, 
        teachers=[teacher], 
        duration_minutes=60
    )
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    # 1. Placement sur l'avant-dernier créneau (17h00) : succès car il déborde sur 17h30 qui existe.
    response = _place(client, course.id, {"timeslot_id": ts1.id})
    assert response.status_code == 200

    # 2. Placement sur le dernier créneau (17h30) : doit échouer (Conflit 409) 
    # car il a besoin de 60 minutes et déborderait de la journée (pas de créneau à 18h00)
    response = _place(client, course.id, {"timeslot_id": ts2.id})
    assert response.status_code == 400
    assert "déborde" in response.json()["detail"].lower()


def test_course_forbid_break_overlap_rejects_straddling_placement(db_session: Session):
    """
    Option "Ne pas chevaucher les récréations" (Course.forbid_break_overlap) : un cours qui
    contient strictement la minute de récréation (matin) configurée doit être rejeté, mais un
    cours sans l'option activée peut se placer sur le même créneau.
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    day_settings = GridDaySettings(day_of_week=1)
    day_settings._via_crud_mixin_create = True
    db_session.add(day_settings)
    db_session.commit()
    day_settings._via_crud_mixin_update = True
    day_settings.hour_day_start_minutes_after_midnight = 480  # 8h00
    day_settings.hour_day_end_minutes_after_midnight = 1080  # 18h00
    db_session.commit()

    # Récréation du matin à 9h30 (570 min) : un cours de 9h00 à 10h00 (540 -> 600) la contient
    # strictement.
    SystemSetting.create(db_session, {"key": "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT", "value": "570"})

    ts = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    course = Course(subject_id=subject.id, school_id=school.id, duration_minutes=60, forbid_break_overlap=True)
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    response = _place(client, course.id, {"timeslot_id": ts.id})
    assert response.status_code == 400
    assert "récréation" in response.json()["detail"].lower()

    # Le même créneau reste accessible pour un cours qui n'a pas coché l'option.
    course.forbid_break_overlap = False
    course._via_crud_mixin_update = True
    db_session.commit()
    response = _place(client, course.id, {"timeslot_id": ts.id})
    assert response.status_code == 200


def test_course_forbid_break_overlap_allows_boundary_touching_placement(db_session: Session):
    """
    Bornes strictes : un cours qui se termine pile sur la minute de récréation (sans la dépasser)
    n'est pas considéré comme un chevauchement.
    """
    from backend.app.core.models.system_setting import SystemSetting
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings

    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()

    day_settings = GridDaySettings(day_of_week=1)
    day_settings._via_crud_mixin_create = True
    db_session.add(day_settings)
    db_session.commit()
    day_settings._via_crud_mixin_update = True
    day_settings.hour_day_start_minutes_after_midnight = 480
    day_settings.hour_day_end_minutes_after_midnight = 1080
    db_session.commit()

    SystemSetting.create(db_session, {"key": "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT", "value": "570"})

    # Créneau de 9h00 à 9h30 (540 -> 570) : se termine exactement sur la récréation, ne la dépasse pas.
    ts = Timeslot(day_of_week=1, minutes_from_midnight=540)
    ts._via_crud_mixin_create = True
    db_session.add(ts)
    db_session.commit()

    course = Course(subject_id=subject.id, school_id=school.id, duration_minutes=30, forbid_break_overlap=True)
    course._via_crud_mixin_create = True
    db_session.add(course)
    db_session.commit()

    response = _place(client, course.id, {"timeslot_id": ts.id})
    assert response.status_code == 200


def test_course_periods_and_type_validation(db_session: Session):
    from backend.app.modules.base_school.models.period_type import PeriodType
    from backend.app.modules.base_school.models.period import Period
    from datetime import date
    
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    
    # 1. Créer deux types de périodes
    pt_semestre = PeriodType.create(db_session, {"name": "Semestre"})
    pt_trimestre = PeriodType.create(db_session, {"name": "Trimestre"})
    
    # 2. Créer des périodes de chaque type
    p_sem1 = Period.create(db_session, {
        "period_type_id": pt_semestre.id,
        "school_id": school.id,
        "code": "S1",
        "name": "Semestre 1",
        "start_date": date(2026, 9, 1),
        "end_date": date(2027, 1, 31)
    })
    p_trim1 = Period.create(db_session, {
        "period_type_id": pt_trimestre.id,
        "school_id": school.id,
        "code": "T1",
        "name": "Trimestre 1",
        "start_date": date(2026, 9, 1),
        "end_date": date(2026, 11, 30)
    })
    db_session.commit()
    
    # 3. Test : Un cours annuel ne peut pas être associé à des périodes
    import pytest
    with pytest.raises(ValueError, match="Un cours annuel"):
        Course.create(db_session, {
            "subject_id": subject.id,
            "school_id": school.id,
            "period_type_id": None,
            "period_ids": [p_sem1.id]
        })
    db_session.rollback()
    
    # 4. Test : Un cours lié à des périodes d'un type différent doit lever une erreur
    with pytest.raises(ValueError, match="ne correspond pas au type de période"):
        Course.create(db_session, {
            "subject_id": subject.id,
            "school_id": school.id,
            "period_type_id": pt_semestre.id,
            "period_ids": [p_trim1.id]
        })
    db_session.rollback()
    
    # 5. Test : Création valide avec le bon type de période
    course = Course.create(db_session, {
        "subject_id": subject.id,
        "school_id": school.id,
        "period_type_id": pt_semestre.id,
        "period_ids": [p_sem1.id]
    })
    db_session.commit()
    assert course.periods[0].id == p_sem1.id


def _make_division_class_parts(db_session, count=2):
    school = db_session.query(School).first()
    division = Division.create(db_session, {"code": "D6E", "name": "6ème", "student_count": 25, "color": "#CCCCCC", "school_id": school.id})
    partition = Partition.create(db_session, {"code": "PART", "name": "Partition", "division_id": division.id})
    return [ClassPart.create(db_session, {"partition_id": partition.id, "name": f"CP{i}"}) for i in range(count)]


def test_course_group_added_cascades_its_class_parts(db_session: Session):
    """
    Un Group "est composé de" ClassPart : l'ajout d'un Group à un Course doit y ajouter
    automatiquement toutes ses ClassPart (Course._apply_group_class_part_cascade, règle 1).
    """
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    cp1, cp2 = _make_division_class_parts(db_session)
    group = Group.create(db_session, {"name": "GRP1", "class_part_ids": [cp1.id, cp2.id]})

    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "group_ids": [group.id]})

    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}
    assert {g.id for g in course.groups} == {group.id}


def test_course_class_part_added_does_not_cascade_to_groups(db_session: Session):
    """L'ajout d'une ClassPart au cours n'a aucun effet sur ses groupes (règle 2, pas de cascade inverse)."""
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    cp1, cp2 = _make_division_class_parts(db_session)
    Group.create(db_session, {"name": "GRP1", "class_part_ids": [cp1.id]})

    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "class_part_ids": [cp1.id]})

    assert {cp.id for cp in course.class_parts} == {cp1.id}
    assert course.groups == []


def test_course_group_removed_cascades_removal_of_its_class_parts(db_session: Session):
    """Le retrait d'un Group du cours retire également toutes ses ClassPart (règle 3)."""
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    # Un prof est ajouté pour que le retrait du groupe ne retire pas la dernière ressource du
    # cours (voir validate_has_at_least_one_resource) : non pertinent pour CE test, qui vérifie
    # uniquement la cascade Group -> ClassPart.
    teacher = Teacher.create(db_session, {"code": "T_GRP_RM", "first_name": "Prof", "last_name": "GrpRm", "school_id": school.id})
    cp1, cp2 = _make_division_class_parts(db_session)
    group = Group.create(db_session, {"name": "GRP1", "class_part_ids": [cp1.id, cp2.id]})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id], "group_ids": [group.id]})
    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}

    course.update(db_session, {"group_ids": []})

    assert course.class_parts == []
    assert course.groups == []


def test_course_group_removal_does_not_strip_class_part_still_required_by_remaining_group(db_session: Session):
    """
    Si une ClassPart est partagée par 2 Group, retirer l'un des Group ne doit pas la retirer
    du cours tant que l'autre Group (toujours présent) en a encore besoin.
    """
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    cp1, cp2 = _make_division_class_parts(db_session)
    group_a = Group.create(db_session, {"name": "GRPA", "class_part_ids": [cp1.id]})
    group_b = Group.create(db_session, {"name": "GRPB", "class_part_ids": [cp1.id, cp2.id]})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "group_ids": [group_a.id, group_b.id]})
    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}

    course.update(db_session, {"group_ids": [group_b.id]})

    # cp1 reste car Groupe B (toujours présent) en a besoin, malgré le retrait de Groupe A
    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}
    assert {g.id for g in course.groups} == {group_b.id}


def test_course_class_part_removed_cascades_removal_of_composed_group_without_further_cascade(db_session: Session):
    """
    Le retrait d'une ClassPart retire tout Group qui en est composé (règle 4), mais SANS
    retirer à son tour les AUTRES ClassPart de ce Group (pas de réaction en chaîne).
    """
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    cp1, cp2 = _make_division_class_parts(db_session)
    group = Group.create(db_session, {"name": "GRP1", "class_part_ids": [cp1.id, cp2.id]})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "group_ids": [group.id]})
    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}

    # On retire seulement cp1 (pas group_ids dans les vals) : le Groupe 1, composé de cp1,
    # doit être retiré du cours -- mais sans retirer à son tour cp2.
    course.update(db_session, {"class_part_ids": [cp2.id]})

    assert {cp.id for cp in course.class_parts} == {cp2.id}
    assert course.groups == []


def test_course_group_and_extra_class_part_added_together_on_update(db_session: Session):
    """Un ajout simultané de group_ids et class_part_ids cumule les deux (règles 1 + 2)."""
    subject = db_session.query(Subject).first()
    school = db_session.query(School).first()
    cp1, cp2 = _make_division_class_parts(db_session)
    group = Group.create(db_session, {"name": "GRP1", "class_part_ids": [cp1.id]})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30})
    assert course.class_parts == []
    assert course.groups == []

    course.update(db_session, {"group_ids": [group.id], "class_part_ids": [cp2.id]})

    assert {cp.id for cp in course.class_parts} == {cp1.id, cp2.id}
    assert {g.id for g in course.groups} == {group.id}


def test_course_child_requires_subject(db_session: Session):
    """Un cours qui a un parent doit obligatoirement avoir sa propre matière."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_REQSUBJ", "first_name": "Prof", "last_name": "ReqSubj", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "is_composed": True, "teacher_ids": [teacher.id]})

    with pytest.raises(ValueError, match="matière"):
        Course.create(db_session, {"school_id": school.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
    db_session.rollback()


def test_course_resource_added_to_child_cascades_to_parent(db_session: Session):
    """Ajouter une ressource à un enfant l'ajoute aussi au parent si elle n'y était pas déjà."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_UP1", "first_name": "Prof", "last_name": "Up1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_UP2", "first_name": "Prof", "last_name": "Up2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id]})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    child.update(db_session, {"teacher_ids": [t1.id, t2.id]})

    assert {t.id for t in parent.teachers} == {t1.id, t2.id}


def test_course_resource_added_to_parent_does_not_cascade_to_children(db_session: Session):
    """Ajouter une ressource au parent n'a aucun effet sur ses enfants (pas de cascade inverse)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_NODOWN1", "first_name": "Prof", "last_name": "NoDown1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_NODOWN2", "first_name": "Prof", "last_name": "NoDown2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id]})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    parent.update(db_session, {"teacher_ids": [t1.id, t2.id]})

    assert {t.id for t in child.teachers} == {t1.id}


def test_course_resource_removed_from_child_does_not_affect_parent(db_session: Session):
    """Retirer une ressource d'un enfant n'a aucun effet sur les ressources du parent."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_NOUP1", "first_name": "Prof", "last_name": "NoUp1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_NOUP2", "first_name": "Prof", "last_name": "NoUp2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})

    child.update(db_session, {"teacher_ids": [t1.id]})

    assert {t.id for t in parent.teachers} == {t1.id, t2.id}


def test_course_resource_removed_from_parent_cascades_to_children(db_session: Session):
    """Retirer une ressource du parent la retire de TOUS ses enfants."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_DOWN1", "first_name": "Prof", "last_name": "Down1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_DOWN2", "first_name": "Prof", "last_name": "Down2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})

    parent.update(db_session, {"teacher_ids": [t1.id]})

    assert {t.id for t in child.teachers} == {t1.id}


def test_course_reparenting_cascades_its_full_resource_set_to_new_parent(db_session: Session):
    """Rattacher un cours existant à un parent y fait remonter TOUTES ses ressources déjà en place, pas seulement celles ajoutées dans le même appel."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_REPARENT1", "first_name": "Prof", "last_name": "Reparent1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_REPARENT2", "first_name": "Prof", "last_name": "Reparent2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id]})
    standalone = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t2.id]})

    standalone.update(db_session, {"parent_id": parent.id})

    assert {t.id for t in parent.teachers} == {t1.id, t2.id}


def test_course_cannot_remove_last_resource(db_session: Session):
    """Impossible de retirer la dernière ressource d'un cours, tous types confondus."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_LASTRES", "first_name": "Prof", "last_name": "LastRes", "school_id": school.id})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})

    with pytest.raises(ValueError, match="dernière ressource"):
        course.update(db_session, {"teacher_ids": []})
    db_session.rollback()


def test_course_resource_removal_from_parent_blocked_if_it_would_empty_a_child(db_session: Session):
    """
    Le retrait en cascade (parent -> enfants) est bloqué si il viderait complètement un enfant
    de toute ressource -- même règle "dernière ressource" que pour un retrait direct.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_BLOCK1", "first_name": "Prof", "last_name": "Block1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_BLOCK2", "first_name": "Prof", "last_name": "Block2", "school_id": school.id})
    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    # L'enfant n'a QUE t1 : le retirer du parent le retirerait aussi de l'enfant, qui se
    # retrouverait sans aucune ressource.
    Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    with pytest.raises(ValueError, match="dernière ressource"):
        parent.update(db_session, {"teacher_ids": [t2.id]})
    db_session.rollback()


# =====================================================================================
# CourseClassroomRequirement — cascade de décrémentation quantité-consciente (plan salles §1.5),
# distincte du mécanisme générique _VENTILATION_RELATIONS des 6 autres relations de ressources
# (classroom_requirements en est explicitement exclu, voir course.py — une même salle/groupe peut
# être nécessaire plusieurs fois, la comparaison par différence d'ensembles d'ids ne s'applique
# pas). Aucune couverture directe avant ces tests : seul le chemin heureux (résolution complète
# 3/3 par le solveur CLASSROOM_ASSIGNMENT) était exercé, dans test_solver.py.
# =====================================================================================

def test_classroom_requirement_leaf_quantity_must_be_one(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_CCRQ1", "first_name": "Prof", "last_name": "Ccrq1", "school_id": school.id})
    room = Classroom.create(db_session, {"code": "CCR_LEAF", "name": "Salle", "school_id": school.id})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})

    with pytest.raises(ValueError, match="quantity=1"):
        CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": room.id, "quantity": 2})
    db_session.rollback()


def test_classroom_requirement_group_quantity_can_exceed_one(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_CCRQ2", "first_name": "Prof", "last_name": "Ccrq2", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_GRP1", "name": "Groupe", "school_id": school.id})
    Classroom.create(db_session, {"code": "CCR_GRP1_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})

    req = CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": group.id, "quantity": 3})
    assert req.quantity == 3


def test_classroom_requirement_child_leaf_room_cascades_to_parent_and_decrements_group_line(db_session: Session):
    """
    Exemple de référence du plan salles §3.1 : un enfant qui reçoit une salle-feuille précise
    appartenant au groupe déjà déclaré sur le parent doit voir cette salle recopiée sur le parent
    (comme les 6 autres relations de ressources) ET la ligne de groupe du parent décrémentée
    d'autant.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_CASC1", "first_name": "Prof", "last_name": "Casc1", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_CASC2", "first_name": "Prof", "last_name": "Casc2", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_CASC_GRP", "name": "Labos", "school_id": school.id})
    l1 = Classroom.create(db_session, {"code": "CCR_CASC_L1", "name": "Labo1", "school_id": school.id, "parent_classroom_id": group.id})
    Classroom.create(db_session, {"code": "CCR_CASC_L2", "name": "Labo2", "school_id": school.id, "parent_classroom_id": group.id})

    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    parent_group_req = CourseClassroomRequirement.create(db_session, {"course_id": parent.id, "classroom_id": group.id, "quantity": 2})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    CourseClassroomRequirement.create(db_session, {"course_id": child.id, "classroom_id": l1.id, "quantity": 1})

    # 1. Copié sur le parent, comme les 6 autres relations (teachers, divisions, ...).
    parent_leaf_lines = db_session.query(CourseClassroomRequirement).filter(
        CourseClassroomRequirement.course_id == parent.id, CourseClassroomRequirement.classroom_id == l1.id
    ).all()
    assert len(parent_leaf_lines) == 1
    assert parent_leaf_lines[0].quantity == 1

    # 2. La ligne de groupe du parent est décrémentée de 2 à 1 (pas supprimée : il en reste).
    db_session.refresh(parent_group_req)
    assert parent_group_req.quantity == 1


def test_classroom_requirement_group_line_deleted_when_quantity_reaches_zero(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_CASC3", "first_name": "Prof", "last_name": "Casc3", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_CASC4", "first_name": "Prof", "last_name": "Casc4", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_ZERO_GRP", "name": "Grp", "school_id": school.id})
    only_leaf = Classroom.create(db_session, {"code": "CCR_ZERO_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})

    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    parent_group_req = CourseClassroomRequirement.create(db_session, {"course_id": parent.id, "classroom_id": group.id, "quantity": 1})
    parent_group_req_id = parent_group_req.id
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    CourseClassroomRequirement.create(db_session, {"course_id": child.id, "classroom_id": only_leaf.id, "quantity": 1})

    assert db_session.get(CourseClassroomRequirement, parent_group_req_id) is None


def test_classroom_requirement_child_leaf_room_outside_group_still_copies_but_does_not_decrement(db_session: Session):
    """Une salle-feuille précise reçue par un enfant mais qui n'appartient PAS au groupe déclaré
    sur le parent : toujours recopiée sur le parent (règle générique, inconditionnelle), mais la
    ligne de groupe du parent reste intacte (aucun lien de filiation entre les deux salles)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_CASC5", "first_name": "Prof", "last_name": "Casc5", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_CASC6", "first_name": "Prof", "last_name": "Casc6", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_OUT_GRP", "name": "Grp", "school_id": school.id})
    Classroom.create(db_session, {"code": "CCR_OUT_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})
    unrelated_room = Classroom.create(db_session, {"code": "CCR_OUT_UNREL", "name": "Salle sans rapport", "school_id": school.id})

    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    parent_group_req = CourseClassroomRequirement.create(db_session, {"course_id": parent.id, "classroom_id": group.id, "quantity": 2})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    CourseClassroomRequirement.create(db_session, {"course_id": child.id, "classroom_id": unrelated_room.id, "quantity": 1})

    parent_leaf_lines = db_session.query(CourseClassroomRequirement).filter(
        CourseClassroomRequirement.course_id == parent.id, CourseClassroomRequirement.classroom_id == unrelated_room.id
    ).all()
    assert len(parent_leaf_lines) == 1  # toujours copiée (règle générique inconditionnelle)

    db_session.refresh(parent_group_req)
    assert parent_group_req.quantity == 2  # inchangée : unrelated_room n'est pas sous ce groupe


def test_classroom_requirement_child_subgroup_requirement_decrements_parent_line_without_copy(db_session: Session):
    """Un enfant qui reçoit sa PROPRE exigence de sous-groupe (pas encore une salle précise) pour
    un sous-groupe imbriqué dans le groupe déclaré sur le parent : décrémente quand même la ligne
    du parent (évite le double-comptage transitoire tant qu'aucune des deux n'est résolue), mais
    n'est PAS recopiée sur le parent (ce n'est pas une salle-feuille — is_leaf=False)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_CASC7", "first_name": "Prof", "last_name": "Casc7", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_CASC8", "first_name": "Prof", "last_name": "Casc8", "school_id": school.id})
    top_group = Classroom.create(db_session, {"code": "CCR_SUB_TOP", "name": "Top", "school_id": school.id})
    sub_group = Classroom.create(db_session, {"code": "CCR_SUB_SUB", "name": "Sous-groupe", "school_id": school.id, "parent_classroom_id": top_group.id})
    Classroom.create(db_session, {"code": "CCR_SUB_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": sub_group.id})

    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    parent_group_req = CourseClassroomRequirement.create(db_session, {"course_id": parent.id, "classroom_id": top_group.id, "quantity": 2})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})

    CourseClassroomRequirement.create(db_session, {"course_id": child.id, "classroom_id": sub_group.id, "quantity": 1})

    # Pas de ligne "sub_group" copiée sur le parent (is_leaf=False, étape 1 sautée).
    parent_subgroup_lines = db_session.query(CourseClassroomRequirement).filter(
        CourseClassroomRequirement.course_id == parent.id, CourseClassroomRequirement.classroom_id == sub_group.id
    ).all()
    assert len(parent_subgroup_lines) == 0

    db_session.refresh(parent_group_req)
    assert parent_group_req.quantity == 1


def test_classroom_requirement_no_cascade_when_course_has_no_parent(db_session: Session):
    """Sanity check : un cours SANS parent (le cas le plus courant) ne doit jamais lever ni
    modifier quoi que ce soit hors de sa propre ligne — la cascade ne se déclenche que
    `course.parent_id is not None`."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_CASC9", "first_name": "Prof", "last_name": "Casc9", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_NOPARENT_GRP", "name": "Grp", "school_id": school.id})
    Classroom.create(db_session, {"code": "CCR_NOPARENT_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})

    req = CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": group.id, "quantity": 1})
    assert req.quantity == 1


def test_classroom_requirement_parent_quantity_manual_reduction_does_not_cascade_to_children(db_session: Session):
    """
    ⚠️ Documente le comportement RÉEL actuel, qui dévie du plan salles §1.5 (« cascade parent ->
    enfants sur réduction manuelle de la quantité du parent : le premier enfant perd l'unité
    correspondante »). _cascade_decrement_parent_group_line ne se déclenche que quand la ligne
    MODIFIÉE appartient à un cours qui a un parent (`course.parent_id is not None`) — une
    réduction manuelle de la ligne de groupe DU PARENT lui-même (qui n'a pas de parent) ne
    déclenche donc aucune cascade vers ses enfants. Ce test fige ce comportement pour éviter
    qu'il ne change silencieusement ; à confirmer avec l'équipe s'il s'agit d'un gap à combler ou
    d'un choix d'implémentation qui a remplacé cette partie du plan.
    """
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    t1 = Teacher.create(db_session, {"code": "T_CASC10", "first_name": "Prof", "last_name": "Casc10", "school_id": school.id})
    t2 = Teacher.create(db_session, {"code": "T_CASC11", "first_name": "Prof", "last_name": "Casc11", "school_id": school.id})
    group = Classroom.create(db_session, {"code": "CCR_MANUAL_GRP", "name": "Grp", "school_id": school.id})
    l1 = Classroom.create(db_session, {"code": "CCR_MANUAL_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})

    parent = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [t1.id, t2.id]})
    parent_group_req = CourseClassroomRequirement.create(db_session, {"course_id": parent.id, "classroom_id": group.id, "quantity": 2})
    child = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "parent_id": parent.id, "duration_minutes": 30, "teacher_ids": [t1.id]})
    CourseClassroomRequirement.create(db_session, {"course_id": child.id, "classroom_id": l1.id, "quantity": 1})

    parent_group_req.update(db_session, {"quantity": 1})

    # Aucune ligne du child n'a été touchée par cette réduction manuelle côté parent.
    child_lines = db_session.query(CourseClassroomRequirement).filter(CourseClassroomRequirement.course_id == child.id).all()
    assert len(child_lines) == 1
    assert child_lines[0].classroom_id == l1.id
    assert child_lines[0].quantity == 1


# =====================================================================================
# Endpoints génériques /api/solver/* (plan_migration_multi_solver.md §5.1-§5.3) — mode client
# (navigateur/WASM). Ces endpoints sont TOUJOURS SolverForge (voir solver_endpoints.py) ;
# contrairement aux tests ci-dessus, ils ne passent jamais par le chemin serveur/thread/
# SolverState — la "résolution" est simulée ici en mutant directement le JSON reçu, comme le
# ferait le Worker WASM, pour vérifier uniquement le câblage HTTP <-> write-back.
# =====================================================================================

@pytest.mark.requires_modules("timetable_solver")

def test_solver_mode_endpoint(db_session: Session):
    """Ne doit PAS dépendre de la valeur ambiante d'instance.yaml (gitignoré, flippée librement
    en dev entre "server"/"client" pour tester le mode client en vrai) — fixe explicitement
    solver_config.execution_mode pour la durée du test, même convention que test_startup_
    checks.py."""
    from backend.app.modules.timetable_solver.models.config import solver_config
    original = solver_config.execution_mode
    try:
        solver_config.execution_mode = "server"
        response = client.get("/api/solver/mode")
        assert response.status_code == 200
        assert response.json() == {"execution_mode": "server"}

        solver_config.execution_mode = "client"
        response = client.get("/api/solver/mode")
        assert response.json() == {"execution_mode": "client"}
    finally:
        solver_config.execution_mode = original


def _solver_lease(kind: str) -> str:
    """Prise du verrou par le « navigateur » avant de lire le problème (audit SEP-1) : le bail est
    ensuite présenté au `GET .../problem` et au `POST .../result`."""
    from backend.app.modules.timetable_solver.solver_routes import server_engine_version
    response = client.post(f"/api/solver/{kind}/claim", json={"engine_version": server_engine_version(), "params": {}})
    assert response.status_code == 200, response.text
    return response.json()["lease_id"]


def _engine_version():
    from backend.app.modules.timetable_solver.solver_routes import server_engine_version
    return server_engine_version()


def test_solver_problem_endpoint_rejects_unknown_kind(db_session: Session):
    response = client.get("/api/solver/NOT_A_DOMAIN/problem")
    assert response.status_code == 404


def test_solver_result_endpoint_rejects_unknown_kind(db_session: Session):
    response = client.post("/api/solver/NOT_A_DOMAIN/result", json={"schedule": {}, "id_by_index": []})
    assert response.status_code == 404


@pytest.mark.requires_modules("timetable_solver")


def test_solver_result_endpoint_rejects_missing_fields(db_session: Session):
    response = client.post("/api/solver/COURSE_PLACEMENT/result", json={"schedule": {}})
    assert response.status_code == 422


@pytest.mark.requires_modules("timetable_solver")


def test_solver_course_placement_problem_and_result_round_trip(db_session: Session):
    """GET .../problem puis POST .../result, sans jamais passer par klepsydrix_solver_wasm (pas
    de navigateur dans ce test) : le JSON reçu est muté directement, comme le ferait le Worker
    après un vrai solve — ne vérifie que le câblage HTTP, pas la qualité d'une résolution."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_SOLVERAPI1", "first_name": "Prof", "last_name": "SolverApi1", "school_id": school.id})
    Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
    db_session.commit()

    lease = _solver_lease("COURSE_PLACEMENT")
    response = client.get("/api/solver/COURSE_PLACEMENT/problem", params={"lease": lease})
    assert response.status_code == 200
    body = response.json()
    schedule, id_by_index = body["schedule"], body["id_by_index"]
    assert len(id_by_index) >= 1
    target_timeslot_id = id_by_index[0]

    # `schedule` est encore la forme "brute" (GET .../problem) — en situation réelle, le Worker la
    # convertit UNE FOIS (course_placement_schedule_from_raw, klepsydrix_solver_wasm) avant de la
    # muter. Pas de navigateur ici : seul `week_type_choice_idx` (lu par `parse_course_placement_
    # solution`) a besoin d'être dérivé à la main, à partir de `week_type`/`week_type_range` —
    # même calcul que la conversion réelle, juste fait ici en Python pour ce seul champ.
    found = False
    for c in schedule["courses"]:
        week_type_range = c["week_type_range"]
        week_type = c.pop("week_type")
        c["week_type_choice_idx"] = week_type_range.index(week_type) if week_type in week_type_range else None
        if c["id"] == course.id:
            c["timeslot_idx"] = 0
            found = True
    assert found

    from backend.app.modules.timetable_solver.solver_routes import server_engine_version
    response = client.post("/api/solver/COURSE_PLACEMENT/result", json={
        "schedule": schedule, "id_by_index": id_by_index, "lease_id": lease, "engine_version": server_engine_version()})
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    db_session.refresh(course)
    assert course.timeslot_id == target_timeslot_id


@pytest.mark.requires_modules("timetable_solver")


def test_solver_classroom_assignment_problem_and_result_round_trip(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_SOLVERAPI2", "first_name": "Prof", "last_name": "SolverApi2", "school_id": school.id})
    ts = Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    group = Classroom.create(db_session, {"code": "SOLVERAPI_GRP", "name": "Groupe", "school_id": school.id})
    leaf = Classroom.create(db_session, {"code": "SOLVERAPI_L1", "name": "L1", "school_id": school.id, "parent_classroom_id": group.id})
    course = Course.create(db_session, {
        "school_id": school.id, "subject_id": subject.id, "duration_minutes": 30,
        "teacher_ids": [teacher.id], "timeslot_id": ts.id,
    })
    req = CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": group.id, "quantity": 1})
    req_id = req.id
    db_session.commit()

    lease = _solver_lease("CLASSROOM_ASSIGNMENT")
    response = client.get("/api/solver/CLASSROOM_ASSIGNMENT/problem", params={"lease": lease})
    assert response.status_code == 200
    body = response.json()
    schedule, id_by_index = body["schedule"], body["id_by_index"]
    leaf_index = id_by_index.index(leaf.id)

    # Convention de `gather_classroom_assignment_data` (classroom_assignment_common.py) : une
    # exigence de groupe à quantity=1 produit UNE SEULE entité d'assignation, id = req.id*100+0.
    target_assignment_id = req_id * 100
    found = False
    for a in schedule["assignments"]:
        if a["id"] == target_assignment_id:
            a["classroom_idx"] = leaf_index
            found = True
    assert found

    from backend.app.modules.timetable_solver.solver_routes import server_engine_version
    response = client.post("/api/solver/CLASSROOM_ASSIGNMENT/result", json={
        "schedule": schedule, "id_by_index": id_by_index, "lease_id": lease, "engine_version": server_engine_version()})
    assert response.status_code == 200

    db_session.expire_all()
    new_reqs = db_session.query(CourseClassroomRequirement).filter_by(course_id=course.id, classroom_id=leaf.id).all()
    assert len(new_reqs) == 1
    assert new_reqs[0].quantity == 1
    # La ligne de groupe d'origine (quantity=1) a été consommée par la scission — supprimée,
    # jamais laissée à quantity=0 (même comportement que le chemin serveur, voir write_back_
    # classroom_assignment_requirements). `.query().filter_by()` plutôt que `.get()`, et `req_id`
    # (capturé avant le commit) plutôt que `req.id` : `req` est déjà dans la map d'identité de
    # cette session, `.get()`/un accès attribut sur l'objet expiré tenterait de le RAFRAÎCHIR
    # après `expire_all()` et lèverait `ObjectDeletedError` au lieu de renvoyer None.
    assert db_session.query(CourseClassroomRequirement).filter_by(id=req_id).first() is None


# -------------------------------------------------------------------------------------------
# Pipeline "Optimiser" en mode client (OPTIMIZE_COURSE_PLACEMENT/OPTIMIZE_CLASSROOM_ASSIGNMENT,
# annexe point 28) — MÊMES domaines/write_back que COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT
# ci-dessus, seule la politique de terminaison (et, pour la 1ère phase, le chaînage via `next`)
# change. Round-trips HTTP, pas de vrai solve (même convention que les tests ci-dessus).
# -------------------------------------------------------------------------------------------

@pytest.mark.requires_modules("timetable_solver")

def test_solver_optimize_course_placement_problem_requires_params(db_session: Session):
    """Contrairement à COURSE_PLACEMENT seul, OPTIMIZE_COURSE_PLACEMENT n'a aucune valeur par
    défaut serveur pour la durée du budget — c'est l'utilisateur qui la choisit dans le wizard
    (wizard_optimize_timetable.py)."""
    lease = _solver_lease("OPTIMIZE_COURSE_PLACEMENT")
    response = client.get("/api/solver/OPTIMIZE_COURSE_PLACEMENT/problem", params={"lease": lease})
    assert response.status_code == 422


@pytest.mark.requires_modules("timetable_solver")


def test_solver_optimize_course_placement_without_replace_rooms_has_no_next(db_session: Session):
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_SOLVERAPI3", "first_name": "Prof", "last_name": "SolverApi3", "school_id": school.id})
    Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
    db_session.commit()

    lease = _solver_lease("OPTIMIZE_COURSE_PLACEMENT")
    response = client.get(
        "/api/solver/OPTIMIZE_COURSE_PLACEMENT/problem",
        params={"max_compute_seconds": 5, "max_no_progress_seconds": 2, "lease": lease},
    )
    assert response.status_code == 200
    body = response.json()
    schedule, id_by_index = body["schedule"], body["id_by_index"]
    target_timeslot_id = id_by_index[0]

    for c in schedule["courses"]:
        week_type_range = c["week_type_range"]
        week_type = c.pop("week_type")
        c["week_type_choice_idx"] = week_type_range.index(week_type) if week_type in week_type_range else None
        if c["id"] == course.id:
            c["timeslot_idx"] = 0

    response = client.post(
        "/api/solver/OPTIMIZE_COURSE_PLACEMENT/result",
        json={"schedule": schedule, "id_by_index": id_by_index, "replace_rooms_with_groups": False,
              "lease_id": lease, "engine_version": _engine_version()},
    )
    assert response.status_code == 200
    assert "next" not in response.json()

    db_session.refresh(course)
    assert course.timeslot_id == target_timeslot_id


@pytest.mark.requires_modules("timetable_solver")


def test_solver_optimize_course_placement_with_replace_rooms_chains_to_classroom_assignment(db_session: Session):
    """`replace_rooms_with_groups=True` doit appliquer la MÊME mutation intermédiaire que le
    chemin serveur (`_reset_classroom_requirements_to_groups`) et annoncer la phase suivante."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_SOLVERAPI4", "first_name": "Prof", "last_name": "SolverApi4", "school_id": school.id})
    Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    group = Classroom.create(db_session, {"code": "SOLVERAPI_GRP2", "name": "Groupe2", "school_id": school.id})
    leaf = Classroom.create(db_session, {"code": "SOLVERAPI_L2", "name": "L2", "school_id": school.id, "parent_classroom_id": group.id})
    course = Course.create(db_session, {"school_id": school.id, "subject_id": subject.id, "duration_minutes": 30, "teacher_ids": [teacher.id]})
    req = CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": leaf.id, "quantity": 1})
    req_id = req.id
    db_session.commit()

    lease = _solver_lease("OPTIMIZE_COURSE_PLACEMENT")
    response = client.get(
        "/api/solver/OPTIMIZE_COURSE_PLACEMENT/problem",
        params={"max_compute_seconds": 5, "max_no_progress_seconds": 2, "lease": lease},
    )
    assert response.status_code == 200
    body = response.json()
    schedule, id_by_index = body["schedule"], body["id_by_index"]

    for c in schedule["courses"]:
        week_type_range = c["week_type_range"]
        week_type = c.pop("week_type")
        c["week_type_choice_idx"] = week_type_range.index(week_type) if week_type in week_type_range else None
        if c["id"] == course.id:
            c["timeslot_idx"] = 0

    response = client.post(
        "/api/solver/OPTIMIZE_COURSE_PLACEMENT/result",
        json={"schedule": schedule, "id_by_index": id_by_index, "replace_rooms_with_groups": True,
              "lease_id": lease, "engine_version": _engine_version()},
    )
    assert response.status_code == 200
    assert response.json()["next"] == {"kind": "OPTIMIZE_CLASSROOM_ASSIGNMENT"}

    # classroom_id est immuable après création (CourseClassroomRequirement._validate_classroom_id_
    # immutable) : la remontée d'un cran scinde (nouvelle ligne au niveau du groupe, l'ancienne
    # ligne-feuille supprimée), jamais une mutation en place — voir _reset_classroom_requirements_
    # to_groups (optimize_pipeline_solver.py).
    db_session.expire_all()
    assert db_session.query(CourseClassroomRequirement).filter_by(id=req_id).first() is None
    new_reqs = db_session.query(CourseClassroomRequirement).filter_by(course_id=course.id, classroom_id=group.id).all()
    assert len(new_reqs) == 1
    assert new_reqs[0].quantity == 1


@pytest.mark.requires_modules("timetable_solver")


def test_solver_optimize_classroom_assignment_problem_and_result_round_trip(db_session: Session):
    """Pas de query params ici (contrairement à OPTIMIZE_COURSE_PLACEMENT) : la phase salles du
    pipeline "Optimiser" n'expose aucun réglage avancé dans son wizard, elle reste donc sur les
    valeurs par défaut serveur (SOLVER_TIME_LIMIT_SECONDS/SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS),
    exactement comme CLASSROOM_ASSIGNMENT seul."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    teacher = Teacher.create(db_session, {"code": "T_SOLVERAPI5", "first_name": "Prof", "last_name": "SolverApi5", "school_id": school.id})
    ts = Timeslot.create(db_session, {"day_of_week": 1, "minutes_from_midnight": 480})
    group = Classroom.create(db_session, {"code": "SOLVERAPI_GRP3", "name": "Groupe3", "school_id": school.id})
    leaf = Classroom.create(db_session, {"code": "SOLVERAPI_L3", "name": "L3", "school_id": school.id, "parent_classroom_id": group.id})
    course = Course.create(db_session, {
        "school_id": school.id, "subject_id": subject.id, "duration_minutes": 30,
        "teacher_ids": [teacher.id], "timeslot_id": ts.id,
    })
    req = CourseClassroomRequirement.create(db_session, {"course_id": course.id, "classroom_id": group.id, "quantity": 1})
    req_id = req.id
    db_session.commit()

    lease = _solver_lease("OPTIMIZE_CLASSROOM_ASSIGNMENT")
    response = client.get("/api/solver/OPTIMIZE_CLASSROOM_ASSIGNMENT/problem", params={"lease": lease})
    assert response.status_code == 200
    body = response.json()
    schedule, id_by_index = body["schedule"], body["id_by_index"]
    leaf_index = id_by_index.index(leaf.id)

    target_assignment_id = req_id * 100
    found = False
    for a in schedule["assignments"]:
        if a["id"] == target_assignment_id:
            a["classroom_idx"] = leaf_index
            found = True
    assert found

    response = client.post(
        "/api/solver/OPTIMIZE_CLASSROOM_ASSIGNMENT/result",
        json={"schedule": schedule, "id_by_index": id_by_index, "lease_id": lease, "engine_version": _engine_version()},
    )
    assert response.status_code == 200
    assert "next" not in response.json()

    db_session.expire_all()
    new_reqs = db_session.query(CourseClassroomRequirement).filter_by(course_id=course.id, classroom_id=leaf.id).all()
    assert len(new_reqs) == 1
    assert new_reqs[0].quantity == 1


def _room_setup(db_session):
    """Deux cours placés sur le même créneau, sans ressource commune : 6A en Salle A, 6B sans salle
    (audit d'architecture, SEP-1 : double réservation d'une salle en saisie manuelle)."""
    school = db_session.query(School).first()
    subject = db_session.query(Subject).first()
    room_a = Classroom(code="SALLE_RA", name="Salle A", capacity=30, school_id=school.id)
    room_b = Classroom(code="SALLE_RB", name="Salle B", capacity=30, school_id=school.id)
    d6a = Division(code="DIV_R6A", name="6A", student_count=25, color="#CCCCCC", school_id=school.id)
    d6b = Division(code="DIV_R6B", name="6B", student_count=25, color="#CCCCCC", school_id=school.id)
    ts = Timeslot(day_of_week=3, minutes_from_midnight=480)
    ts_later = Timeslot(day_of_week=3, minutes_from_midnight=720)
    for obj in (room_a, room_b, d6a, d6b, ts, ts_later):
        obj._via_crud_mixin_create = True
    db_session.add_all([room_a, room_b, d6a, d6b, ts, ts_later])
    db_session.commit()
    requirement = CourseClassroomRequirement(classroom_id=room_a.id, quantity=1)
    requirement._via_crud_mixin_create = True
    in_room_a = Course(subject_id=subject.id, divisions=[d6a], timeslot_id=ts.id, classroom_requirements=[requirement], school_id=school.id)
    other = Course(subject_id=subject.id, divisions=[d6b], timeslot_id=ts.id, school_id=school.id)
    for obj in (in_room_a, other):
        obj._via_crud_mixin_create = True
    db_session.add_all([in_room_a, other])
    db_session.commit()
    return room_a, room_b, ts, ts_later, in_room_a, other


def test_room_added_to_a_placed_course_through_the_course_is_checked(db_session: Session):
    """Salle ajoutée par la fiche du cours (liste des exigences, `classroom_requirement_ids`)."""
    room_a, room_b, ts, ts_later, in_room_a, other = _room_setup(db_session)
    response = client.patch(f"/api/generic/courses/{other.id}", json={"classroom_requirement_ids": [{"classroom_id": room_a.id, "quantity": 1}]})
    # Même refus que sur la grille, quelle que soit la route (audit SEP-6 point 4) : 409
    # `PLACEMENT_CONFLICT`, avec les cours qui gênent et la place demandée.
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["code"] == "PLACEMENT_CONFLICT" and "salle est déjà occupée" in body["message"]
    assert [c["course_id"] for c in body["details"]["conflicts"]] == [in_room_a.id]
    assert body["details"]["course"] == {"id": other.id, "name": other.display_name, "timeslot_id": ts.id, "week_type": "W",
                                         "duration_minutes": other.duration_minutes}


def test_room_requirement_created_on_its_own_is_checked(db_session: Session):
    """Exigence créée seule (`POST /api/generic/course_classroom_requirements`, liste intégrée ou
    import) sur un cours déjà placé : même règle que validate_placement_conflicts, refusée sans
    écriture si la salle-feuille est déjà occupée sur un créneau qui chevauche."""
    room_a, room_b, ts, ts_later, in_room_a, other = _room_setup(db_session)
    response = client.post("/api/generic/course_classroom_requirements", json={"course_id": other.id, "classroom_id": room_a.id, "quantity": 1})
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "PLACEMENT_CONFLICT" and "salle est déjà occupée" in response.json()["message"]
    db_session.expire_all()
    assert db_session.query(CourseClassroomRequirement).filter_by(course_id=other.id).count() == 0

    # Une autre salle, libre : acceptée.
    response = client.post("/api/generic/course_classroom_requirements", json={"course_id": other.id, "classroom_id": room_b.id, "quantity": 1})
    assert response.status_code == 200, response.text


def test_room_requirement_on_an_unplaced_or_non_overlapping_course_is_accepted(db_session: Session):
    room_a, room_b, ts, ts_later, in_room_a, other = _room_setup(db_session)
    other._via_crud_mixin_update = True
    other.timeslot_id = ts_later.id
    db_session.commit()
    response = client.post("/api/generic/course_classroom_requirements", json={"course_id": other.id, "classroom_id": room_a.id, "quantity": 1})
    assert response.status_code == 200, response.text


def test_room_conflict_from_the_orm_lists_the_blocking_courses(db_session: Session):
    """Même erreur que validate_placement_conflicts (`PlacementConflictError`, cours gênants
    listés) ; une ligne écrite par un calcul (`_solver_result`) n'est pas revalidée (décision
    SEP-1 : le résultat d'un calcul n'est pas contrôlé à l'enregistrement)."""
    from backend.app.modules.timetable_base.models.course import PlacementConflictError
    room_a, room_b, ts, ts_later, in_room_a, other = _room_setup(db_session)
    with pytest.raises(PlacementConflictError) as error:
        CourseClassroomRequirement.create(db_session, {"course_id": other.id, "classroom_id": room_a.id, "quantity": 1})
    assert [c["course_id"] for c in error.value.conflicts] == [in_room_a.id]
    assert error.value.conflicts[0]["resources"] == [{"type": "classroom", "id": room_a.id, "name": room_a.display_name}]
    db_session.rollback()

    room_a, other = db_session.merge(room_a), db_session.merge(other)
    CourseClassroomRequirement.create(db_session, {"course_id": other.id, "classroom_id": room_a.id, "quantity": 1, "_solver_result": True})
    db_session.commit()


def test_room_requirement_cannot_bypass_the_check_through_the_api(db_session: Session):
    room_a, room_b, ts, ts_later, in_room_a, other = _room_setup(db_session)
    response = client.post("/api/generic/course_classroom_requirements",
                           json={"course_id": other.id, "classroom_id": room_a.id, "quantity": 1, "_solver_result": True})
    assert response.status_code in (400, 409, 422), response.text
    db_session.expire_all()
    assert db_session.query(CourseClassroomRequirement).filter_by(course_id=other.id).count() == 0
