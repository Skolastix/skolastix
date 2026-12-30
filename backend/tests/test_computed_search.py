"""
Champs calculés non stockés filtrables par une **méthode de recherche** (`@exposed(search=…)`, le
`search=` d'Odoo) — décision n° 20 du suivi de l'audit d'architecture (2026-12-30),
core/models/computed_search.py, architecture.md § 5.I point 6.

- Comparaison en Python avec la sémantique des domaines (`values_matching`) : valeurs vides,
  `!=`/`not in` qui les retiennent (n° 4 du tableau des décisions), valeur incomparable refusée.
- Déclarations refusées (champ stocké, `hybrid_property`, opérateurs sans méthode, méthode
  introuvable, opérateur inconnu).
- Premier usage, par l'API : `student_accompaniment_projects.unaccompanied_course_count` — lien
  « Ouvrir » et comptage du point à traiter du tableau de bord, opérateurs, négation `!`,
  combinaison avec les autres termes, opérateur non accepté (400), ni tri ni regroupement, domaine
  rendu par la méthode, droits (valeur calculée avec les règles du lecteur, `id in` combiné au
  filtre de lecture), calcul en lot (le nombre de requêtes ne dépend pas du nombre de projets).
"""
import json
from datetime import date

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker

from backend.app.core.models.computed_search import values_matching
from backend.tests.db_test_utils import make_test_engine

# --- Comparaison en Python ----------------------------------------------------------------------

VALUES = {1: 0, 2: 3, 3: None, 4: 5}


@pytest.mark.parametrize("operator, value, expected", [
    ("=", 3, [2]),
    ("=", 0, [1]),
    ("!=", 3, [1, 3, 4]),          # la valeur vide est « différente de 3 », comme Odoo
    (">", 0, [2, 4]),              # une valeur vide n'est jamais « > 0 »
    (">=", 3, [2, 4]),
    ("<", 3, [1]),
    ("<=", 3, [1, 2]),
    ("in", [0, 5], [1, 4]),
    ("not in", [0, 5], [2, 3]),    # la valeur vide est « hors de la liste »
    ("=", False, [3]),             # `= false` : valeur vide (0 n'est pas vide)
    ("!=", False, [1, 2, 4]),      # `!= false` : valeur renseignée
    ("=", None, [3]),
    (">", None, []),               # comparaison à NULL : jamais vraie
])
def test_values_matching_follows_domain_semantics(operator, value, expected):
    assert values_matching(VALUES, operator, value) == expected


def test_values_matching_booleans_and_text():
    flags = {1: True, 2: False, 3: None}
    assert values_matching(flags, "=", False) == [2, 3]   # booléen : faux ou vide
    assert values_matching(flags, "!=", False) == [1]
    assert values_matching(flags, "=", True) == [1]
    names = {1: "Dupont", 2: "DURAND", 3: None}
    assert values_matching(names, "ilike", "du") == [1, 2]
    assert values_matching(names, "like", "Du") == [1]


def test_values_matching_refuses_incomparable_value():
    with pytest.raises(ValueError, match="invalide"):
        values_matching(VALUES, ">", "abc")


# --- Déclarations refusées ----------------------------------------------------------------------

def test_declarations_refused():
    from sqlalchemy.ext.hybrid import hybrid_property

    from backend.app.core.models.base import exposed

    with pytest.raises(TypeError, match="stocké"):
        exposed(store=True, depends=("x",), search="_search_x")
    with pytest.raises(TypeError, match="sans `search`"):
        exposed(search_operators=("=",))
    with pytest.raises(TypeError, match="hybrid_property"):
        exposed(search="_search_x")(hybrid_property(lambda self: 1))


def test_unknown_method_or_operator_refused():
    from backend.app.core.models.base import exposed
    from backend.app.core.models.computed_search import search_method

    class Missing:
        @exposed(search="_nowhere")
        @property
        def value(self) -> int:
            return 1

    class Unknown:
        @exposed(search="_search_value", search_operators=("=", "child_of"))
        @property
        def value(self) -> int:
            return 1

        @classmethod
        def _search_value(cls, db, operator, value):
            return []

    with pytest.raises(TypeError, match="introuvable"):
        search_method(Missing, "value")
    with pytest.raises(TypeError, match="inconnus"):
        search_method(Unknown, "value")
    assert search_method(Unknown, "missing") is None


# --- Premier usage, par l'API -------------------------------------------------------------------

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
_ACTING = {"user_id": None}
RESOURCE = "/api/generic/student_accompaniment_projects"
FIELD = "unaccompanied_course_count"
api = pytest.mark.requires_modules("base_school_french", "timetable_base")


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


def _build(db, extra_projects: int = 0) -> dict:
    """Une classe, deux cours placés le lundi (8 h, 9 h) ; l'accompagnant S1 est affecté au premier.
    Projets : A (S1 actif : le 2ᵉ cours sans accompagnant → 1), B (S2, affecté à aucun cours → 2),
    C (sans accompagnant → 0), D (S1, lien clos depuis longtemps → 0 : la valeur dépend du jour) ;
    `extra_projects` projets de plus comme B, pour la mesure du lot."""
    from backend.app.core.models import SystemSetting
    from backend.app.core.models.base import Base
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.division import Division
    from backend.app.modules.base_school.models.mef import Mef, MefDivision
    from backend.app.modules.base_school.models.non_teaching_staff import NonTeachingStaff
    from backend.app.modules.base_school.models.ref_accompaniment_project_type import RefAccompanimentProjectType
    from backend.app.modules.base_school.models.ref_grade import RefGrade
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.student import (
        Student,
        StudentAccompanimentProject,
        StudentAccompanimentStaffLink,
    )
    from backend.app.modules.base_school.models.subject import Subject
    from backend.app.modules.base_school.models.teacher import Teacher
    from backend.app.modules.timetable_base.models.course import Course
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings
    from backend.app.modules.timetable_base.models.modality import Modality
    from backend.app.modules.timetable_base.models.timeslot import Timeslot

    SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "60"})
    # Modalité par défaut des cours (`Course.modality_id`, défaut 1) : clé étrangère vérifiée sous PostgreSQL.
    Modality.create(db, {"code": "CG", "name": "COURS", "long_name": "COURS GENERAL"})
    if "ref_weighting_coefficients" in Base.metadata.tables:  # pondération par défaut (timetable_preparation)
        from backend.app.modules.timetable_preparation.models.ref_weighting_coefficient import RefWeightingCoefficient
        RefWeightingCoefficient.create(db, {"weighting_coefficient": 1.0})
    for day_of_week in range(1, 8):
        db.execute(Base.metadata.tables["grid_day_settings"].insert().values(day_of_week=day_of_week))
    db.commit()
    monday = db.query(GridDaySettings).filter(GridDaySettings.day_of_week == 1).first()
    monday.update(db, {"hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 720})

    def slot(minutes):
        return db.query(Timeslot).filter(Timeslot.day_of_week == 1, Timeslot.minutes_from_midnight == minutes).one().id

    school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
    grade = RefGrade.create(db, {"name": "4EME"})
    mef = Mef.create(db, {"school_id": school.id, "code_national": "MEF4", "name": "4e", "ref_grade_id": grade.id,
                          "max_students_per_class": 30, "forecast_student_count": 30})
    division = Division.create(db, {"code": "4A", "name": "4e A", "school_id": school.id})
    MefDivision.create(db, {"mef_id": mef.id, "division_id": division.id, "forecast_student_count": 30})
    discipline = Discipline.create(db, {"code": "SCI", "name": "Sciences"})
    subject = Subject.create(db, {"code": "MATH", "code_nomenclature": "MATH1", "short_name": "Maths", "name": "Maths", "discipline_id": discipline.id})
    teacher = Teacher.create(db, {"code": "T1", "first_name": "Marc", "last_name": "Dupont", "school_id": school.id})
    s1 = NonTeachingStaff.create(db, {"first_name": "Nora", "last_name": "Un", "role": "AESH", "school_id": school.id})
    s2 = NonTeachingStaff.create(db, {"first_name": "Lina", "last_name": "Deux", "role": "AESH", "school_id": school.id})
    common = {"subject_id": subject.id, "school_id": school.id, "duration_minutes": 60, "teacher_ids": [teacher.id], "division_ids": [division.id]}
    first = Course.create(db, {**common, "timeslot_id": slot(480), "non_teaching_staff_ids": [s1.id]})
    second = Course.create(db, {**common, "timeslot_id": slot(540)})
    pps = RefAccompanimentProjectType.create(db, {"code": "PPS", "name": "PPS", "has_timetable_adjustment": True})

    def project(first_name, staff=None, **link):
        student = Student.create(db, {"first_name": first_name, "last_name": "Élève", "division_id": division.id, "mef_id": mef.id})
        record = StudentAccompanimentProject.create(db, {"student_id": student.id, "project_type_id": pps.id})
        if staff is not None:
            StudentAccompanimentStaffLink.create(db, {"project_id": record.id, "non_teaching_staff_id": staff.id, **link})
        return record.id

    ids = {
        "A": project("Alice", s1), "B": project("Basile", s2), "C": project("Chloé"),
        "D": project("Denis", s1, begin_date=date(2000, 1, 1), end_date=date(2000, 6, 30)),
    }
    for index in range(extra_projects):
        project(f"Extra {index}", s2)
    db.commit()
    return {"projects": ids, "courses": {"first": first.id, "second": second.id}}


@pytest.fixture
def data():
    from backend.app.core.database import current_db_user, get_db
    from backend.app.core.models import User
    from backend.app.core.models.access import ResGroup
    from backend.app.core.models.base import Base
    from backend.app.core.modules.security import sync_rights
    from backend.app.main import app

    def acting_user(db=Depends(get_db)):
        db.skolastix_user_id = _ACTING["user_id"]
        return db.get(User, _ACTING["user_id"]) if _ACTING["user_id"] is not None else None

    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = acting_user
    db = TestSessionLocal()
    try:
        sync_rights(db)
        built = _build(db)
        admin = User.create(db, {"first_name": "Ada", "last_name": "Admin", "email": None})
        db.query(ResGroup).filter(ResGroup.name == "Admin").one().update(db, {"user_ids": [admin.id]})
        db.commit()
        _ACTING["user_id"] = admin.id
        yield {**built, "admin": admin.id, "app": app, "db": db}
    finally:
        db.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(data):
    return TestClient(data["app"], raise_server_exceptions=False)


def _search(client, domain, **params):
    response = client.get(RESOURCE, params={"domain": json.dumps(domain), "fields": f"id,{FIELD}", "limit": 1000, **params})
    assert response.status_code == 200, response.text
    body = response.json()
    return {item["id"]: item[FIELD] for item in body["items"]}, body["total"]


def _names(data, found):
    return sorted(name for name, record_id in data["projects"].items() if record_id in found)


@api
def test_capabilities_filterable_only(client):
    """Schéma servi à l'interface : la capacité que lit `tileData.ts::serverCanCount` pour compter
    au serveur, et la liste pour proposer le champ au filtre (pas au tri ni au regroupement)."""
    schemas = client.get("/api/ui/schema").json()["components"]["schemas"]
    # La ligne de liste (`_ListRow`) si le modèle en a une, sinon le schéma de lecture (resourceSchema.ts).
    row = schemas.get("student_accompaniment_projects_ListRow") or schemas["student_accompaniment_projects_ReadPayload"]
    published = row["properties"][FIELD]
    assert {k: published.get(k) for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": False, "filterable": True, "groupable": False}
    assert "aggregator" not in published


@api
@pytest.mark.parametrize("domain, expected", [
    ([[FIELD, ">", 0]], ["A", "B"]),               # point à traiter et son lien « Ouvrir »
    ([[FIELD, "=", 0]], ["C", "D"]),
    ([[FIELD, "=", 2]], ["B"]),
    ([[FIELD, "!=", 1]], ["B", "C", "D"]),
    ([[FIELD, ">=", 1], [FIELD, "<", 2]], ["A"]),
    ([[FIELD, "in", [0, 2]]], ["B", "C", "D"]),
    ([[FIELD, "not in", [0, 2]]], ["A"]),
    (["!", [FIELD, ">", 0]], ["C", "D"]),          # négation : tout ce que la méthode n'a pas rendu
    (["|", [FIELD, "=", 2], ["id", "=", "C"]], ["B", "C"]),
    ([[FIELD, "!=", False]], ["A", "B", "C", "D"]),  # une valeur nulle est renseignée
    ([[FIELD, "=", False]], []),
])
def test_filter_through_the_list_route(client, data, domain, expected):
    domain = [[term[0], term[1], data["projects"][term[2]]] if isinstance(term, list) and term[0] == "id" else term
              for term in domain]
    found, total = _search(client, domain)
    assert _names(data, found) == expected
    assert total == len(expected)
    # La valeur affichée est bien celle qui a été comparée.
    expected_values = {"A": 1, "B": 2, "C": 0, "D": 0}
    assert {name: found[record_id] for name, record_id in data["projects"].items() if record_id in found} == \
        {name: expected_values[name] for name in expected}


@api
def test_dashboard_counter_and_open_link(client, data):
    """La tuile compte au serveur (`?domain=&fields=id&limit=1`, `total`), le lien « Ouvrir » ouvre
    la liste filtrée — le domaine du point à traiter de timetable_base/ui.json."""
    response = client.get(RESOURCE, params={"domain": json.dumps([[FIELD, ">", 0]]), "fields": "id", "limit": 1})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 2
    found, _total = _search(client, [[FIELD, ">", 0]], limit=80, skip=0)
    assert _names(data, found) == ["A", "B"]


@api
@pytest.mark.parametrize("params, message", [
    ({"domain": json.dumps([[FIELD, "ilike", "1"]])}, "opérateurs acceptés"),
    ({"domain": json.dumps([[FIELD, "any", []]])}, "opérateurs acceptés"),
    ({"domain": json.dumps([[FIELD, "in", 2]])}, "liste"),
    ({"domain": json.dumps([[FIELD, ">", "abc"]])}, "invalide"),
    ({"order": FIELD}, "Tri impossible"),
])
def test_refusals(client, params, message):
    response = client.get(RESOURCE, params=params)
    assert response.status_code == 400, response.text
    assert message in response.json()["message"]


@api
def test_read_group(client, data):
    """Filtrable dans le domaine d'un `read_group`, jamais regroupable."""
    response = client.get(f"{RESOURCE}/read_group", params={"groupby": FIELD})
    assert response.status_code == 400
    response = client.get(f"{RESOURCE}/read_group", params={"groupby": "project_type_id", "domain": json.dumps([[FIELD, ">", 0]])})
    assert response.status_code == 200, response.text
    assert [group["__count"] for group in response.json()["groups"]] == [2]


@api
def test_method_may_return_a_domain(client, data, monkeypatch):
    """Une méthode qui rend un domaine plutôt que des identifiants : il est compilé à son tour."""
    from backend.app.modules.base_school.models.student import StudentAccompanimentProject

    wanted = data["projects"]["C"]
    monkeypatch.setattr(StudentAccompanimentProject, "_search_unaccompanied_course_count",
                        classmethod(lambda cls, db, operator, value: [["id", "=", wanted]]))
    found, _total = _search(client, [[FIELD, ">", 0]])
    assert _names(data, found) == ["C"]
    found, _total = _search(client, ["!", [FIELD, ">", 0]])
    assert _names(data, found) == ["A", "B", "D"]


@api
def test_rights_value_computed_with_reader_rules(client, data):
    """La méthode est appelée avec les règles de lecture de l'utilisateur : un compte qui ne lit que
    les projets A et B et le seul premier cours voit B à 1 (son seul cours lisible, sans
    accompagnant) — la valeur que la colonne lui affiche —, et jamais C ni D."""
    from backend.app.core.api.generic import MODEL_MAP
    from backend.app.core.models import User
    from backend.app.core.models.access import IrModelAccess, ResGroup

    db = data["db"]
    projects, courses = data["projects"], data["courses"]
    restrictions = {
        "student_accompaniment_projects": json.dumps([["id", "in", [projects["A"], projects["B"]]]]),
        "courses": json.dumps([["id", "=", courses["first"]]]),
    }
    group = ResGroup.create(db, {"name": "Lecteurs restreints"})
    for table in sorted({model.__tablename__ for model in MODEL_MAP.values() if hasattr(model, "__tablename__")}):
        IrModelAccess.create(db, {"model": table, "group_id": group.id, "perm_read": True, "domain": restrictions.get(table)})
    user = User.create(db, {"first_name": "Compte", "last_name": "Restreint", "email": None})
    group.update(db, {"user_ids": [user.id]})
    db.commit()

    assert _names(data, _search(client, [[FIELD, "=", 2]])[0]) == ["B"]  # administrateur : 2
    _ACTING["user_id"] = user.id
    found, total = _search(client, [[FIELD, ">", 0]])
    assert (_names(data, found), total) == (["B"], 1)       # A : son seul cours lisible est accompagné
    assert found[projects["B"]] == 1
    found, total = _search(client, [[FIELD, "=", 0]])
    assert (_names(data, found), total) == (["A"], 1)       # C et D (0) ne sont pas lisibles
    found, total = _search(client, ["!", [FIELD, "=", 1]])
    assert (_names(data, found), total) == (["A"], 1)       # la négation ne rouvre rien d'illisible


@api
def test_search_is_computed_in_batch():
    """Le nombre de requêtes de la recherche ne dépend pas du nombre de projets : la méthode calcule
    en lot (`accompaniment_hours_batch`), jamais un calcul par projet avec ses requêtes."""
    from backend.app.core.models.base import Base
    from backend.app.modules.base_school.models.student import StudentAccompanimentProject

    counts = []
    for extra in (0, 6):
        Base.metadata.create_all(bind=test_engine)
        db = TestSessionLocal()
        try:
            _build(db, extra_projects=extra)
            db.expire_all()
            statements = []

            def count(conn, cursor, statement, parameters, context, executemany):
                statements.append(statement)

            event.listen(test_engine, "before_cursor_execute", count)
            try:
                ids = StudentAccompanimentProject._search_unaccompanied_course_count(db, ">", 0)
            finally:
                event.remove(test_engine, "before_cursor_execute", count)
            assert len(ids) == 2 + extra
            counts.append(len(statements))
        finally:
            db.close()
            Base.metadata.drop_all(bind=test_engine)
    assert counts[0] == counts[1], counts
