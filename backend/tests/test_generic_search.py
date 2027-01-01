"""
Recherche au serveur des listes génériques — audit d'architecture du 2026-12-29, SEP-5 temps 2
(architecture.md § 5.I) : `?domain=` et `order=` sur la route de liste, route `read_group`, champs
calculés triables, filtrables et regroupables seulement s'ils ont une expression SQL.

- Le jeu de cas commun des deux évaluateurs du langage de domaines (`domain_parity_cases.json`,
  rejoué par le navigateur dans `frontend/src/utils/domain.parity.test.ts`) est rejoué ici À TRAVERS
  la route de liste : la liste servie par le serveur rend les mêmes lignes que l'évaluateur du
  navigateur.
- Tri (lien trié sur le nom de l'enregistrement lié, vides en dernier, champ lié), pagination
  stable, total exact, domaines mal formés refusés (400), champs privés et calculés refusés.
- `read_group` : regroupement par lien (avec son nom), many2many, booléen, date (jour, semaine,
  mois, année), agrégats, `__domain` de chaque groupe, droits de lecture ordinaires.
- Invariant : tout champ publié triable se trie au serveur, tout champ publié regroupable se
  regroupe au serveur (sur tous les modèles de l'instance).
"""
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core.api.generic import MODEL_MAP
from backend.app.core.api.search import field_capabilities
from backend.app.core.database import current_db_user, get_db
from backend.app.core.models import SystemSetting, User
from backend.app.core.models.access import IrModelAccess, ResGroup
from backend.app.core.models.base import Base, TransientModel
from backend.app.core.modules.security import sync_rights
from backend.app.main import app
from backend.app.modules.base_school.models.school import School
from backend.app.modules.base_school.models.teacher import Teacher
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french", "timetable_base")

CASES = json.loads((Path(__file__).parent / "domain_parity_cases.json").read_text(encoding="utf-8"))

# Champs de plus que ceux du jeu commun, par code d'enseignant : civilité (many2one), naissance
# (date : un mardi et un dimanche de la même semaine), maximum d'heures par jour (champ lié à la
# ligne de contraintes de l'enseignant) et sexe (sélection).
EXTRA = {
    "A1": {"title": "Monsieur", "birth_date": date(1980, 1, 15), "max_hours_per_day": 6, "gender": "M"},
    "B2": {"title": None, "birth_date": None, "max_hours_per_day": None, "gender": None},
    "C3": {"title": "Madame", "birth_date": date(1980, 1, 20), "max_hours_per_day": 5, "gender": "F"},
}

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


def _user_in_group(db, group_name: str, accesses: dict) -> int:
    """Un compte dans un groupe qui ne lit que `accesses` ({table: domaine JSON ou None})."""
    group = ResGroup.create(db, {"name": group_name})
    for table, domain in accesses.items():
        IrModelAccess.create(db, {"model": table, "group_id": group.id, "perm_read": True, "domain": domain})
    user = User.create(db, {"first_name": "Compte", "last_name": group_name, "email": None})
    group.update(db, {"user_ids": [user.id]})
    return user.id


@pytest.fixture(scope="module")
def data():
    from backend.app.modules.base_school.models.discipline import Discipline
    from backend.app.modules.base_school.models.ref_title import RefTitle
    from backend.app.modules.base_school.models.subject import Subject

    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_db_user] = override_current_db_user
    db = TestSessionLocal()
    try:
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        sync_rights(db)
        school = School.create(db, {"uai": "1234567A", "name": "Collège Test"})
        titles = {name: RefTitle.create(db, {"name": name, "code": code}).id for name, code in (("Monsieur", "M"), ("Madame", "MME"))}
        discipline = Discipline.create(db, {"code": "LET", "name": "Lettres"})
        subjects = [
            Subject.create(db, {"code": code, "short_name": code, "name": code, "discipline_id": discipline.id, "code_nomenclature": nomenclature})
            for code, nomenclature in (("FRANC", "020700"), ("LATIN", "021500"))
        ]
        by_number = {number: subject.id for number, subject in enumerate(subjects, start=1)}
        teachers = {}
        for record in CASES["records"]:
            extra = EXTRA[record["code"]]
            values = {
                "school_id": school.id, "first_name": "Prof", **{k: v for k, v in record.items() if k != "subject_ids"},
                "subject_ids": [by_number[number] for number in record["subject_ids"]],
                "title_id": titles[extra["title"]] if extra["title"] else None, "birth_date": extra["birth_date"],
                "gender": extra["gender"],
            }
            teacher = Teacher.create(db, values)
            if extra["max_hours_per_day"] is not None:
                teacher.update(db, {"max_hours_per_day": extra["max_hours_per_day"]})
            teachers[record["code"]] = teacher.id
        admin = User.create(db, {"first_name": "Ada", "last_name": "Admin", "email": None})
        db.query(ResGroup).filter(ResGroup.name == "Admin").one().update(db, {"user_ids": [admin.id]})
        # Lit les enseignants A1 et C3 seulement, et la seule matière FRANC.
        restricted = _user_in_group(db, "Lecteurs restreints", {
            "teachers": json.dumps([["code", "in", ["A1", "C3"]]]),
            "subjects": json.dumps([["code", "=", "FRANC"]]),
        })
        nothing = _user_in_group(db, "Sans enseignants", {"subjects": None})
        db.commit()
        yield {"teachers": teachers, "subjects": by_number, "titles": titles,
               "admin": admin.id, "restricted": restricted, "nothing": nothing}
    finally:
        db.close()
        _ACTING["user_id"] = None
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_db_user, None)
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def client(data):
    _ACTING["user_id"] = data["admin"]
    yield TestClient(app, raise_server_exceptions=False)
    _ACTING["user_id"] = None


def _codes(client, domain=None, **params):
    if domain is not None:
        params["domain"] = json.dumps(domain)
    response = client.get("/api/generic/teachers", params={"fields": "code", "limit": 1000, **params})
    assert response.status_code == 200, response.text
    return [item["code"] for item in response.json()["items"]]


def _numbered(domain, numbers_to_ids):
    def value(field, raw):
        if field != "subject_ids" or isinstance(raw, bool):
            return raw
        return [numbers_to_ids[v] for v in raw] if isinstance(raw, list) else numbers_to_ids[raw]
    return [[t[0], t[1], value(t[0], t[2])] if isinstance(t, list) else t for t in domain]


# --- Domaines : parité avec le navigateur ----------------------------------------------------------

@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: json.dumps(case["domain"], ensure_ascii=False))
def test_list_route_matches_the_shared_expectation(client, data, case):
    """Les cas communs aux deux évaluateurs, à travers la route de liste (`?domain=`)."""
    assert sorted(_codes(client, _numbered(case["domain"], data["subjects"]))) == sorted(case["expected"])


def test_domain_combines_with_the_other_filters(client, data):
    assert _codes(client, [["step", "!=", False]], ids=str(data["teachers"]["A1"])) == ["A1"]
    assert _codes(client, [["step", "!=", False]], is_board_member="false") == ["C3"]


def test_many2one_designated_by_its_key(client):
    """Un many2one se désigne par sa clé étrangère, comme chez Odoo : chemin, `any`, nom."""
    assert _codes(client, [["title_id.code", "=", "M"]]) == ["A1"]
    assert _codes(client, [["title_id", "any", [["code", "=", "MME"]]]]) == ["C3"]
    assert _codes(client, [["title_id", "ilike", "mada"]]) == ["C3"]
    assert sorted(_codes(client, [["title_id", "=", False]])) == ["B2"]


def test_display_name_is_searched_by_name(client):
    assert sorted(_codes(client, [["display_name", "ilike", "mart"]])) == ["A1", "C3"]


def test_dates_are_compared_as_dates(client):
    assert _codes(client, [["birth_date", ">=", "1980-01-16"]]) == ["C3"]
    assert sorted(_codes(client, [["birth_date", "!=", False]])) == ["A1", "C3"]


def test_related_field_filters_sorts_and_groups_on_the_server(client):
    """Champ lié à la ligne de contraintes (sous-requête corrélée) : même valeur qu'en Python."""
    assert _codes(client, [["max_hours_per_day", ">=", 6]]) == ["A1"]
    assert _codes(client, [["max_hours_per_day", "=", False]]) == ["B2"]
    assert _codes(client, order="max_hours_per_day") == ["C3", "A1", "B2"]
    groups = client.get("/api/generic/teachers/read_group", params={"groupby": "max_hours_per_day"}).json()["groups"]
    assert [(g["max_hours_per_day"], g["__count"]) for g in groups] == [(5, 1), (6, 1), (None, 1)]


@pytest.mark.parametrize("domain, message", [
    ("pas du json", "JSON"),
    ('{"code": "A1"}', "JSON"),
    ('["|", ["code", "=", "A1"]]', "incomplet"),
    ('[["code", "="]]', "invalide"),
    ('[["code", "contient", "A"]]', "non supporté"),
    ('[["inconnu", "=", 1]]', "inconnu"),
    ('[["subject_ids", "any", "FRANC"]]', "any"),
    ('[["birth_date", "=", "15/01/1980"]]', "date"),
    # Nom d'usage calculé en Python : seule la recherche par nom (`ilike`, `like`) est possible.
    ('[["display_name", "=", "Prof Martin"]]', "calculé"),
])
def test_malformed_domains_are_refused(client, domain, message):
    response = client.get("/api/generic/teachers", params={"domain": domain})
    assert response.status_code == 400, response.text
    assert message in response.json()["detail"] or message == "inconnu"


def test_private_and_unpublished_fields_are_refused(client):
    for params in ({"domain": '[["password_hash", "ilike", "a"]]'}, {"order": "password_hash"}):
        response = client.get("/api/generic/users", params=params)
        assert response.status_code == 400, response.text
        assert "password_hash" in response.json()["detail"]


def test_a_virtual_resource_is_not_searched_on_the_server(client):
    virtual = next(name for name, model in MODEL_MAP.items() if isinstance(model, type) and issubclass(model, TransientModel))
    response = client.get(f"/api/generic/{virtual}", params={"domain": '[["id", "=", 1]]'})
    assert response.status_code == 400
    assert "ne se filtre pas côté serveur" in response.json()["detail"]


# --- Tri et pagination -----------------------------------------------------------------------------

def test_order_on_columns_with_empty_values_last(client):
    assert _codes(client, order="last_name") == ["B2", "A1", "C3"]
    assert _codes(client, order="step desc") == ["C3", "A1", "B2"]
    assert _codes(client, order="step") == ["A1", "C3", "B2"]


def test_a_link_sorts_on_the_linked_record_name(client):
    """Madame avant Monsieur, quel que soit l'ordre de création ; sans civilité en dernier."""
    assert _codes(client, order="title_id") == ["C3", "A1", "B2"]
    assert _codes(client, order="title_id desc") == ["A1", "C3", "B2"]


@pytest.mark.parametrize("order", ["display_name", "subject_ids", "title_id.name", "relation_names"])
def test_a_field_that_does_not_sort_on_the_server_is_refused(client, order):
    assert client.get("/api/generic/teachers", params={"order": order}).status_code == 400


def test_paging_is_stable_and_the_total_exact(client, data):
    """Toutes les lignes ont la même valeur de tri pour B2 et C3 (non membres) : l'id départage."""
    seen = []
    for skip in range(3):
        body = client.get("/api/generic/teachers", params={
            "fields": "code", "order": "is_board_member", "limit": 1, "skip": skip,
            "domain": json.dumps([["code", "!=", "Z9"]]),
        }).json()
        assert body["total"] == 3
        seen += [item["id"] for item in body["items"]]
    assert sorted(seen) == sorted(data["teachers"].values()) and len(set(seen)) == 3


# --- read_group --------------------------------------------------------------------------------------

def _groups(client, **params):
    response = client.get("/api/generic/teachers/read_group", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_read_group_by_many2one_with_names_and_domains(client):
    body = _groups(client, groupby="title_id")
    assert body["length"] == 3
    assert [(g["title_id"], g["__count"]) for g in body["groups"]] == [
        ([2, "Madame"], 1), ([1, "Monsieur"], 1), (None, 1)]
    # Le domaine d'un groupe rend ses lignes.
    assert [_codes(client, g["__domain"]) for g in body["groups"]] == [["C3"], ["A1"], ["B2"]]


def test_read_group_aggregates(client):
    groups = _groups(client, groupby="is_board_member", fields="step:sum,step:avg,step:max,step")["groups"]
    assert groups == [
        {"is_board_member": False, "__count": 2, "step:sum": 7, "step:avg": 7.0, "step:max": 7, "step": 7,
         "__domain": [["is_board_member", "=", False]]},
        {"is_board_member": True, "__count": 1, "step:sum": 3, "step:avg": 3.0, "step:max": 3, "step": 3,
         "__domain": [["is_board_member", "=", True]]},
    ]


def test_read_group_by_many2many(client, data):
    groups = _groups(client, groupby="subject_ids")["groups"]
    assert [(g["subject_ids"], g["__count"]) for g in groups] == [
        ([data["subjects"][1], "FRANC"], 1), ([data["subjects"][2], "LATIN"], 2), (None, 1)]
    assert [sorted(_codes(client, g["__domain"])) for g in groups] == [["A1"], ["A1", "C3"], ["B2"]]


@pytest.mark.parametrize("granularity, expected", [
    ("day", [("1980-01-15", 1), ("1980-01-20", 1), (None, 1)]),
    ("week", [("1980-01-14", 2), (None, 1)]),  # le lundi de la semaine
    ("month", [("1980-01-01", 2), (None, 1)]),
    ("year", [("1980-01-01", 2), (None, 1)]),
])
def test_read_group_by_date(client, granularity, expected):
    spec = f"birth_date:{granularity}"
    groups = _groups(client, groupby=spec)["groups"]
    assert [(g[spec], g["__count"]) for g in groups] == expected
    assert sorted(_codes(client, groups[0]["__domain"])) == (["A1", "C3"] if granularity != "day" else ["A1"])


def test_read_group_default_granularity_is_the_month(client):
    assert [g["birth_date"] for g in _groups(client, groupby="birth_date")["groups"]] == ["1980-01-01", None]


def test_read_group_lazy_and_not_lazy(client):
    lazy = _groups(client, groupby="is_board_member,title_id")["groups"]
    assert [set(g) - {"__count", "__domain"} for g in lazy] == [{"is_board_member"}] * 2
    full = _groups(client, groupby="is_board_member,title_id", lazy="false")["groups"]
    assert [(g["is_board_member"], g["title_id"] and g["title_id"][1], g["__count"]) for g in full] == [
        (False, "Madame", 1), (False, None, 1), (True, "Monsieur", 1)]
    assert [_codes(client, g["__domain"]) for g in full] == [["C3"], ["B2"], ["A1"]]


def test_read_group_order_limit_and_domain(client):
    body = _groups(client, groupby="subject_ids", orderby="__count desc", limit=1)
    assert body["length"] == 3 and [g["__count"] for g in body["groups"]] == [2]
    body = _groups(client, groupby="is_board_member", domain=json.dumps([["code", "!=", "B2"]]))
    assert [(g["is_board_member"], g["__count"]) for g in body["groups"]] == [(False, 1), (True, 1)]
    assert body["groups"][0]["__domain"] == [["code", "!=", "B2"], ["is_board_member", "=", False]]


@pytest.mark.parametrize("params", [
    {"groupby": "display_name"},                # calculé en Python
    {"groupby": "photo"},                       # non publié dans la ligne de liste
    {"groupby": "code:month"},                  # période sur un texte
    {"groupby": "birth_date:quarter"},          # période inconnue
    {"groupby": "title_id", "fields": "code:sum"},     # champ non agrégeable
    {"groupby": "title_id", "fields": "title_id"},     # clé étrangère : pas d'agrégat
    {"groupby": "title_id", "fields": "step:median"},  # agrégat inconnu
    {"groupby": "title_id", "orderby": "step desc"},   # ordre sur un agrégat non demandé
    {"groupby": "title_id", "domain": "[[\"password_hash\", \"=\", 1]]"},
])
def test_read_group_refuses_invalid_requests(client, params):
    assert client.get("/api/generic/teachers/read_group", params=params).status_code == 400


# --- read_group avec `expand` : les premières lignes de chaque groupe, en une requête -------------

def _expanded(client, groupby, **params):
    """`{clé du groupe: codes de ses lignes}` d'un `read_group` avec `expand`."""
    body = _groups(client, groupby=groupby, expand="true", expand_fields="code", **params)
    key = lambda value: tuple(value) if isinstance(value, list) else value  # noqa: E731
    return {key(g[groupby]): [row["code"] for row in g["__records"]] for g in body["groups"]}


@pytest.mark.parametrize("groupby, expected", [
    # many2one (avec son nom), sélection, booléen, date (semaine), champ lié (sous-requête corrélée)
    ("title_id", {(2, "Madame"): ["C3"], (1, "Monsieur"): ["A1"], None: ["B2"]}),
    ("gender", {"F": ["C3"], "M": ["A1"], None: ["B2"]}),
    ("is_board_member", {False: ["B2", "C3"], True: ["A1"]}),
    ("birth_date:week", {"1980-01-14": ["A1", "C3"], None: ["B2"]}),
    ("max_hours_per_day", {5: ["C3"], 6: ["A1"], None: ["B2"]}),
])
def test_read_group_expand_gives_the_first_rows_of_each_group(client, groupby, expected):
    assert _expanded(client, groupby, expand_orderby="code") == expected


def test_read_group_expand_by_many2many_puts_a_row_in_each_of_its_groups(client, data):
    franc, latin = data["subjects"][1], data["subjects"][2]
    assert _expanded(client, "subject_ids", expand_orderby="code desc") == {
        (franc, "FRANC"): ["A1"], (latin, "LATIN"): ["C3", "A1"], None: ["B2"]}


def test_read_group_expand_limit_and_order_per_group(client):
    # Deux non-membres : la limite s'applique dans chaque groupe, dans l'ordre demandé.
    assert _expanded(client, "is_board_member", expand_limit=1, expand_orderby="code desc") == {False: ["C3"], True: ["A1"]}
    assert _expanded(client, "is_board_member", expand_limit=1, expand_orderby="code") == {False: ["B2"], True: ["A1"]}
    # Sans ordre : celui du modèle (`__default_order__`), comme la liste ; l'effectif reste complet.
    body = _groups(client, groupby="is_board_member", expand="true", expand_limit=1, expand_fields="code")
    listed = {g["is_board_member"]: _codes(client, g["__domain"])[:1] for g in body["groups"]}
    assert {g["is_board_member"]: [r["code"] for r in g["__records"]] for g in body["groups"]} == listed
    assert [g["__count"] for g in body["groups"]] == [2, 1]


def test_read_group_expand_rows_are_list_rows(client, data):
    """Mêmes lignes que la route de liste : projection, `relation_names` ; sans projection, toutes
    les colonnes de la ligne de liste."""
    body = _groups(client, groupby="is_board_member", expand="true", expand_fields="code,title_id", expand_orderby="code")
    a1 = body["groups"][1]["__records"][0]
    listed = client.get("/api/generic/teachers", params={"fields": "code,title_id", "ids": str(data["teachers"]["A1"])}).json()["items"][0]
    assert a1 == listed and a1["relation_names"] == {"title_id": [data["titles"]["Monsieur"], "Monsieur"]}
    full = _groups(client, groupby="is_board_member", expand="true", expand_orderby="code")["groups"][1]["__records"][0]
    assert full == client.get("/api/generic/teachers", params={"ids": str(data["teachers"]["A1"])}).json()["items"][0]


def test_read_group_expand_only_for_the_groups_of_the_page_and_under_the_guard(client):
    body = _groups(client, groupby="title_id", expand="true", expand_fields="code", limit=2, offset=1)
    assert [[r["code"] for r in g["__records"]] for g in body["groups"]] == [["A1"], ["B2"]]
    # Plus de groupes dans la page que le garde-fou : aucune ligne (pas de dépliage d'office).
    body = _groups(client, groupby="title_id", expand="true", expand_max_groups=2)
    assert len(body["groups"]) == 3 and all("__records" not in g for g in body["groups"])
    assert all("__records" not in g for g in _groups(client, groupby="title_id")["groups"])


@pytest.mark.parametrize("params", [
    {"groupby": "is_board_member,title_id", "lazy": "false"},  # un seul regroupement à la fois
    {"groupby": "title_id", "expand_orderby": "display_name"},   # ordre non triable au serveur
    {"groupby": "title_id", "expand_fields": "password_hash"},   # champ hors de la ligne de liste
    {"groupby": "title_id", "expand_limit": "0"},
    {"groupby": "title_id", "expand_limit": "1001"},
])
def test_read_group_expand_refuses_invalid_requests(client, params):
    response = client.get("/api/generic/teachers/read_group", params={"expand": "true", **params})
    assert response.status_code in (400, 422), response.text


# --- Droits ------------------------------------------------------------------------------------------

def test_rights_apply_to_lists_read_group_and_traversed_relations(client, data):
    # Administrateur : A1 et C3 enseignent le latin.
    assert sorted(_codes(client, [["subject_ids", "any", [["code", "=", "LATIN"]]]])) == ["A1", "C3"]

    _ACTING["user_id"] = data["restricted"]
    assert sorted(_codes(client)) == ["A1", "C3"]
    # La matière LATIN n'est pas lisible : un filtre qui la traverse ne la teste pas.
    assert _codes(client, [["subject_ids", "any", [["code", "=", "LATIN"]]]]) == []
    assert _codes(client, [["subject_ids.code", "=", "LATIN"]]) == []
    assert _codes(client, [["subject_ids", "ilike", "LAT"]]) == []
    assert sorted(_codes(client, [["subject_ids.code", "=", "FRANC"]])) == ["A1"]
    groups = _groups(client, groupby="is_board_member", fields="step:sum")["groups"]
    assert [(g["is_board_member"], g["__count"], g["step:sum"]) for g in groups] == [(False, 1, 7), (True, 1, 3)]
    # Le nom d'une civilité reste visible (comme dans une ligne), sans droit sur les civilités.
    assert [g["title_id"] for g in _groups(client, groupby="title_id")["groups"]] == [[2, "Madame"], [1, "Monsieur"]]
    # `expand` : les lignes lisibles seulement, avec les noms visibles d'une ligne.
    assert _expanded(client, "is_board_member", expand_orderby="code") == {False: ["C3"], True: ["A1"]}
    # Groupes d'un many2many : ceux de `read_group` (le nom d'une cible reste visible), lignes lisibles.
    assert _expanded(client, "subject_ids", expand_orderby="code") == {
        (data["subjects"][1], "FRANC"): ["A1"], (data["subjects"][2], "LATIN"): ["A1", "C3"]}

    _ACTING["user_id"] = data["nothing"]
    assert _groups(client, groupby="title_id") == {"length": 0, "groups": []}
    assert _groups(client, groupby="title_id", expand="true") == {"length": 0, "groups": []}


# --- Capacités publiées = ce que fait le serveur ---------------------------------------------------

def test_computed_fields_publish_their_server_capabilities():
    teachers = field_capabilities(MODEL_MAP["teachers"])
    assert {k: teachers["max_hours_per_day"][k] for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": True, "filterable": True, "groupable": True}
    assert {k: teachers["display_name"][k] for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": False, "filterable": True, "groupable": False}
    assert teachers["step"]["aggregator"] == "sum"
    assert "aggregator" not in teachers["title_id"] and "aggregator" not in teachers["is_board_member"]
    subjects = field_capabilities(MODEL_MAP["subjects"])
    assert subjects["display_name"]["sortable"] is True  # nom générique : la colonne `name`
    courses = field_capabilities(MODEL_MAP["courses"])
    # Calculé en Python, sans expression SQL : aucune capacité.
    assert {k: courses["weighted_duration_minutes"][k] for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": False, "filterable": False, "groupable": False}
    # Champ calculé stocké (core/models/stored.py) : une colonne, capable comme une colonne.
    assert {k: courses["unassigned_classroom_count"][k] for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": True, "filterable": True, "groupable": True}
    assert teachers["hsa_duration_minutes"]["aggregator"] == "sum"
    # `hybrid_property` : le même calcul en Python et en SQL.
    half_board = field_capabilities(MODEL_MAP["half_board_services"])
    assert half_board["end_minutes_after_midnight"]["sortable"] is True
    assert field_capabilities(MODEL_MAP["services"])["total_weekly_duration_minutes"]["aggregator"] == "sum"
    # Méthode de recherche (`@exposed(search=…)`, le `search=` d'Odoo) : filtrable, et seulement filtrable.
    projects = field_capabilities(MODEL_MAP["student_accompaniment_projects"])
    assert {k: projects["unaccompanied_course_count"][k] for k in ("sortable", "filterable", "groupable")} == \
        {"sortable": False, "filterable": True, "groupable": False}
    assert "aggregator" not in projects["unaccompanied_course_count"]
    assert projects["accompanied_minutes"]["filterable"] is False


def _real_models():
    return [(name, model) for name, model in MODEL_MAP.items()
            if not (isinstance(model, type) and issubclass(model, TransientModel))]


def test_every_published_capability_works_on_the_server(data):
    """Tout champ publié triable se trie, tout champ publié filtrable se filtre (`!= false`), tout
    champ publié regroupable se regroupe, au serveur, sur chaque modèle : une colonne qui se
    présente comme triable l'est vraiment (tables vides, requêtes exécutées). Le filtre passe par la
    garde de la recherche d'une liste (`ListDomainGuard`), comme au serveur : un champ calculé à
    méthode de recherche (`@exposed(search=…)`) y est filtrable, et seulement filtrable."""
    from backend.app.core.access_control import compile_search_domain
    from backend.app.core.api.read_group import _parse_groupby, ranked_rows_query, read_group
    from backend.app.core.api.search import ListDomainGuard
    from backend.app.core.models.computed_search import search_method

    db = TestSessionLocal()
    failures = []
    by_search_method = []
    try:
        for name, model in _real_models():
            groupable = [f for f, p in field_capabilities(model).items() if p.get("groupable") is not False]
            for field, published in field_capabilities(model).items():
                savepoint = db.begin_nested()  # PostgreSQL : une erreur n'emporte pas les suivantes
                try:
                    if published.get("sortable") is not False:
                        db.execute(select(model.id).order_by(*model.order_clauses(field)).limit(1)).all()
                    if published.get("filterable") is not False:
                        operator = "ilike" if field == "display_name" else "!="
                        value = "x" if field == "display_name" else False
                        clause = compile_search_domain(model, [[field, operator, value]], None, ListDomainGuard(db))
                        db.execute(select(model.id).where(clause).limit(1)).all()
                        if search_method(model, field) is not None:
                            by_search_method.append(f"{name}.{field}")
                    if published.get("groupable") is not False:
                        read_group(db, model, groupby=[field], limit=1)
                        # `expand` : la requête des premières lignes de chaque groupe (fonction de
                        # fenêtre), exécutée même sur une table vide.
                        group = _parse_groupby(db, model, [field])[0]
                        db.execute(ranked_rows_query(db, model, group, None, order=None, per_group=1, keys=[None])).all()
                    if published.get("aggregator") and groupable:
                        read_group(db, model, groupby=groupable[:1], fields=[field], limit=1)
                except Exception as error:  # noqa: BLE001 — on relève tout, pour un seul rapport
                    failures.append(f"{name}.{field}: {type(error).__name__}: {error}"[:300])
                finally:
                    savepoint.rollback()
    finally:
        db.rollback()
        db.close()
    assert failures == []
    # Le cas des champs filtrables par une méthode de recherche est bien couvert.
    assert "student_accompaniment_projects.unaccompanied_course_count" in by_search_method
