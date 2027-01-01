"""
Bornes `min`/`max` déclarées dans l'`info` des champs, vérifiées par le serveur à chaque écriture
(core/models/bounds.py ; architecture.md § 5.L ; suivi de l'audit, entrée 42) : refus
`VALIDATION_ERROR` avec `details.fields` par la route générique (POST, PATCH), l'import générique,
l'ORM appelé par une méthode et les lignes d'une liste intégrée ; valeur aux bornes et valeur vide
acceptées ; une valeur ancienne hors bornes reste lisible et n'empêche pas de modifier un autre champ.

Les modèles métier (salles, temps de trajet, services de demi-pension, classes) servent de cobayes au
mécanisme du socle.
"""
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from backend.app.core.data_exchange.formats import Table
from backend.app.core.data_exchange.importer import import_table, suggest_mapping
from backend.app.core.errors import VALIDATION_ERROR, FieldValidationError
from backend.app.core.i18n import use_language
from backend.app.core.models import SystemSetting
from backend.app.core.models.base import Base
from backend.app.core.models.bounds import bound_errors
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSessionLocal()
    try:
        from backend.app.modules.base_school.models.school import School
        SystemSetting.create(session, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        School.create(session, {"uai": "1234567A", "name": "Collège Test"})
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from backend.app.core.database import current_db_user, get_db
    from backend.app.main import app

    def override_get_db():
        session = TestSessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)


def _classroom(client, code="S1", **values):
    return client.post("/api/generic/classrooms", json={"code": code, "name": "Salle 1", "school_id": 1, **values})


def _assert_refused(response, field, message):
    assert response.status_code == 400, response.text
    body = response.json()
    assert body["code"] == VALIDATION_ERROR
    assert body["details"]["fields"] == [{"field": field, "label": body["details"]["fields"][0]["label"], "message": message}]
    assert body["message"] == message


# --- Route générique -------------------------------------------------------------------------

def test_post_refuse_une_valeur_sous_le_minimum(client):
    _assert_refused(_classroom(client, capacity=0), "capacity", "Le champ « Capacité de places » doit valoir au moins 1.")
    assert client.get("/api/generic/classrooms").json()["total"] == 0


def test_post_refuse_une_valeur_au_dessus_du_maximum(client):
    _assert_refused(_classroom(client, capacity=201), "capacity", "Le champ « Capacité de places » doit valoir au plus 200.")


def test_valeurs_aux_bornes_et_valeur_vide_acceptees(client):
    assert _classroom(client, capacity=1).status_code == 200
    assert _classroom(client, "S2", capacity=200).status_code == 200
    created = _classroom(client, "S3", capacity=None)
    assert created.status_code == 200 and created.json()["capacity"] is None


def test_patch_refuse_et_n_ecrit_rien(client):
    room = _classroom(client, capacity=30).json()
    response = client.patch(f"/api/generic/classrooms/{room['id']}", json={"name": "Renommée", "capacity": 0})
    _assert_refused(response, "capacity", "Le champ « Capacité de places » doit valoir au moins 1.")
    stored = client.get(f"/api/generic/classrooms/{room['id']}").json()
    assert (stored["name"], stored["capacity"]) == ("Salle 1", 30)


def test_plusieurs_champs_refuses_ensemble(client):
    a = client.post("/api/generic/sites", json={"code": "A", "name": "Principal"}).json()["id"]
    b = client.post("/api/generic/sites", json={"code": "B", "name": "Annexe"}).json()["id"]
    travel = client.post("/api/generic/site_travel_times", json={"from_site_id": a, "to_site_id": b, "duration_minutes": 181})
    assert travel.status_code == 400
    assert [entry["field"] for entry in travel.json()["details"]["fields"]] == ["duration_minutes"]
    assert travel.json()["details"]["fields"][0]["message"] == "Le champ « Durée (min) » doit valoir au plus 180."


def test_message_en_anglais(client):
    response = client.post("/api/generic/classrooms", json={"code": "S1", "name": "Salle 1", "school_id": 1, "capacity": 0},
                           headers={"Accept-Language": "en"})
    assert response.status_code == 400
    message = response.json()["details"]["fields"][0]["message"]
    assert "doit valoir" not in message and "at least 1" in message, message
    assert response.json()["message"] == message


def test_duree_affichee_en_heures(client):
    response = client.post("/api/generic/half_board_services", json={
        "name": "1er service", "start_minutes_after_midnight": 690, "duration_minutes": 601,
    })
    assert response.status_code == 400, response.text
    assert response.json()["details"]["fields"][0]["message"] == "Le champ « Durée » doit valoir au plus 10h."


def test_le_schema_de_lecture_ne_porte_pas_les_bornes_en_contrainte(client, db):
    """Une donnée existante hors bornes (écrite avant le contrôle) reste lisible, en liste comme en fiche."""
    room = _classroom(client, capacity=30).json()
    db.execute(text("UPDATE classrooms SET capacity = 0 WHERE id = :id"), {"id": room["id"]})
    db.commit()
    assert client.get(f"/api/generic/classrooms/{room['id']}").json()["capacity"] == 0
    assert client.get("/api/generic/classrooms").json()["items"][0]["capacity"] == 0


def test_valeur_ancienne_hors_bornes_n_empeche_pas_de_modifier_un_autre_champ(client, db):
    room = _classroom(client, capacity=30).json()
    db.execute(text("UPDATE classrooms SET capacity = 0 WHERE id = :id"), {"id": room["id"]})
    db.commit()
    # Autre champ seul, puis la ligne entière renvoyée telle quelle (valeur inchangée : pas contrôlée).
    assert client.patch(f"/api/generic/classrooms/{room['id']}", json={"name": "Renommée"}).status_code == 200
    assert client.patch(f"/api/generic/classrooms/{room['id']}", json={"name": "Encore", "capacity": 0}).status_code == 200
    # Une nouvelle valeur du champ, elle, est contrôlée.
    _assert_refused(client.patch(f"/api/generic/classrooms/{room['id']}", json={"capacity": -1}),
                    "capacity", "Le champ « Capacité de places » doit valoir au moins 1.")


# --- ORM (méthodes, assistants), champ lié, liste intégrée -------------------------------------

def _school(db):
    from backend.app.modules.base_school.models.school import School
    return db.query(School).one()


def test_orm_create_et_update_refusent(db):
    from backend.app.modules.timetable_base.models.classroom import Classroom
    with pytest.raises(FieldValidationError) as refused:
        Classroom.create(db, {"code": "S1", "name": "Salle 1", "school_id": _school(db).id, "capacity": 0})
    assert refused.value.fields[0]["field"] == "capacity"
    assert isinstance(refused.value, ValueError)  # le code qui attrape les erreurs métier la voit comme elles
    room = Classroom.create(db, {"code": "S1", "name": "Salle 1", "school_id": _school(db).id, "capacity": 30})
    with pytest.raises(FieldValidationError):
        room.update(db, {"capacity": 500})


def test_champ_lie_porte_ses_propres_bornes(db):
    """`Teacher.max_hours_per_day` (champ lié vers la ligne de contraintes) : au plus 12, comme l'affiche
    la fiche de l'enseignant, même si la colonne cible n'a pas de maximum."""
    from backend.app.modules.base_school.models.teacher import Teacher
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": _school(db).id})
    with pytest.raises(FieldValidationError) as refused:
        teacher.update(db, {"max_hours_per_day": 13})
    assert refused.value.fields[0]["field"] == "max_hours_per_day"
    teacher.update(db, {"max_hours_per_day": 12})
    assert teacher.max_hours_per_day == 12
    with pytest.raises(FieldValidationError):
        teacher.update(db, {"max_hours_per_day": -1})


def test_ligne_d_une_liste_integree_refusee_sous_la_liste(db):
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    school = _school(db)
    grade = RefGrade.create(db, {"name": "6EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF_TEST", "name": "MEF", "ref_grade_id": grade.id})
    with pytest.raises(FieldValidationError) as refused:
        Division.create(db, {"code": "6A", "name": "6ème A", "school_id": school.id, "student_count": 25,
                             "mef_link_ids": [{"mef_id": mef.id, "forecast_student_count": 51}]})
    assert refused.value.fields == [{"field": "mef_link_ids", "label": "Effectif prévu",
                                     "message": "Le champ « Effectif prévu » doit valoir au plus 50."}]


def test_valeur_non_numerique_laissee_aux_autres_controles():
    from backend.app.modules.timetable_base.models.classroom import Classroom
    assert bound_errors(Classroom, {"capacity": "beaucoup", "name": "x", "unknown": 3}) == []
    assert bound_errors(Classroom, {"capacity": "0"})[0]["field"] == "capacity"
    with use_language("en"):
        assert "at least" in bound_errors(Classroom, {"capacity": 0})[0]["message"]


# --- Import générique ----------------------------------------------------------------------

def test_import_un_message_par_ligne(db):
    from backend.app.modules.timetable_base.models.classroom import Classroom
    header = ["code", "name", "school_id", "capacity"]
    rows = [["S1", "Salle 1", "Collège Test", "30"], ["S2", "Salle 2", "Collège Test", "0"], ["S3", "Salle 3", "Collège Test", "250"]]
    report = import_table(db, Classroom, Table(header=header, rows=rows),
                          suggest_mapping(Classroom, header), dry_run=True)
    messages = [(issue.line, issue.column, issue.message) for issue in report.errors]
    assert messages == [
        (3, "capacity", "Le champ « Capacité de places » doit valoir au moins 1."),
        (4, "capacity", "Le champ « Capacité de places » doit valoir au plus 200."),
    ]


# --- Contrôles écrits à la main retirés (suivi de l'audit, entrée 43) ----------------------------

@pytest.mark.requires_modules("timetable_preparation")
def test_les_bornes_declarees_remplacent_les_controles_ecrits_a_la_main(db):
    """
    Scores d'un élève, seuil d'une spécialité, priorité et plafond d'une préférence de niveau, heure
    négative d'un créneau : leurs contrôles `@constrains` doublaient la borne déclarée et sont retirés.
    Les mêmes valeurs sont refusées par la borne (mêmes limites, incluses), `None` accepté là où il
    l'était. Gardés : le débordement et le multiple de la durée standard d'un créneau (plus stricts
    que `max: 1440`), la dotation négative de `TrmdDotation` (modèle transitoire, hors du mécanisme).
    """
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.student import Student
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.timeslot import Timeslot
    from backend.app.modules.timetable_preparation.models.specialty_group_config import SpecialtyGroupConfig
    from backend.app.modules.timetable_preparation.models.student import StudentPlanning
    from backend.app.modules.timetable_preparation.models.teacher_grade_preference import TeacherGradePreference
    from backend.app.modules.timetable_preparation.models.trmd_dotation import TrmdDotation

    assert not hasattr(StudentPlanning, "_check_scores_within_range")
    assert not hasattr(SpecialtyGroupConfig, "_check_max_students_positive")
    assert not hasattr(TeacherGradePreference, "_validate_priority")
    assert not hasattr(TeacherGradePreference, "_validate_max_class_count")

    def refused(cls, vals):
        return [entry["field"] for entry in bound_errors(cls, vals)]

    for field in ("attendance_score", "academic_score", "behavior_score"):
        assert refused(Student, {field: 0}) == [field] and refused(Student, {field: 11}) == [field]
        assert refused(Student, {field: 1}) == refused(Student, {field: 10}) == refused(Student, {field: None}) == []
    assert refused(SpecialtyGroupConfig, {"max_students_per_group": 0}) == ["max_students_per_group"]
    assert refused(SpecialtyGroupConfig, {"max_students_per_group": 1}) == []

    # Priorité et plafond, par l'ORM (la ligne de préférence est créée avec l'enseignant).
    RefGrade.create(db, {"name": "6EME"})
    Teacher.create(db, {"code": "T1", "first_name": "Ada", "last_name": "Lovelace", "school_id": _school(db).id})
    preference = db.query(TeacherGradePreference).one()
    for vals in ({"priority": 0}, {"priority": 6}, {"max_class_count": -1}):
        with pytest.raises(FieldValidationError):
            preference.update(db, vals)
    for vals in ({"priority": 1}, {"priority": 5}, {"max_class_count": 0}, {"max_class_count": None}):
        preference.update(db, vals)

    # Créneau : l'heure négative refusée par la borne, le reste par le contrôle gardé.
    with pytest.raises(FieldValidationError):
        Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": -30})
    with pytest.raises(ValueError, match="déborde sur la journée suivante"):
        Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 1440})
    with pytest.raises(ValueError, match="multiple exact"):
        Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 485})
    assert Timeslot.create(db, {"day_of_week": 1, "minutes_from_midnight": 0}).minutes_from_midnight == 0

    # Dotation : modèle transitoire, son propre refus reste (sinon un total négatif recevrait le message
    # « HSA au-delà du global »).
    dotation = TrmdDotation.read(db, {"id": _school(db).id})[0]
    dotation.update(db, {"dotation_total": 10, "dotation_hsa": 2})
    dotation = TrmdDotation.read(db, {"id": _school(db).id})[0]
    with pytest.raises(ValueError, match="ne peut pas être négative"):
        dotation.update(db, {"dotation_total": -1})
