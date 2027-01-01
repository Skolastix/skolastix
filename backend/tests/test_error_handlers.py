"""
Tests de la traduction HTTP des exceptions métier (core/error_handlers.py) — voir architecture.md
§18.J. Ce sont aussi les **tests de contrat de l'enveloppe d'erreur** (audit d'architecture SEP-6
point 4) : chaque type d'erreur produit `{"code", "message", "details", "detail"}`. Exercés sur une app FastAPI jetable : c'est la raison d'être de
`register_exception_handlers()` en tant que fonction séparée, et ça évite d'ajouter des routes
factices à l'application réelle (que le garde-fou de routage refuserait, à juste titre).

Le test qui compte le plus est le dernier : une exception INATTENDUE doit produire un 500, pas un
400. C'est précisément ce que l'ancien `except Exception` fourre-tout des endpoints génériques
empêchait — un bug serveur y était annoncé au client comme une erreur de saisie.
"""
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend.app.core.error_handlers import register_exception_handlers
from backend.app.core.errors import AppError, ConfirmationRequiredError, RecordNotFoundError, declare_error_code
from backend.app.core.exclusive_mode import ExclusiveModeActiveError, StaleSolveLeaseError
from backend.app.core.models.base import AccessDeniedError, UnsupportedOperationError


def _app_raising(exception):
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boum")
    def boum():
        raise exception

    return app


def _envelope(code, message, details=None):
    return {"code": code, "message": message, "details": details or {}, "detail": message}


@pytest.mark.parametrize("exception, expected_status, expected_code", [
    (AccessDeniedError("Droit « write » refusé sur courses."), 403, "ACCESS_DENIED"),
    (UnsupportedOperationError("Création interdite sur ce modèle."), 405, "UNSUPPORTED_OPERATION"),
    (ExclusiveModeActiveError("Une résolution est en cours."), 423, "SOLVE_IN_PROGRESS"),
    (StaleSolveLeaseError("Le calcul ne donne plus de nouvelles."), 409, "SOLVE_LEASE_STALE"),
    (RecordNotFoundError("Cours non trouvé"), 404, "NOT_FOUND"),
    (ValueError("Une salle ne peut pas être son propre groupe parent."), 400, "VALIDATION_ERROR"),
])
def test_business_exceptions_are_mapped(exception, expected_status, expected_code):
    """Le message métier est renvoyé tel quel : il est écrit pour être lu par l'utilisateur."""
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == expected_status
    assert response.json() == _envelope(expected_code, str(exception))


def test_app_error_carries_its_details_and_declared_status():
    """Une erreur « avec charge utile » : son code déclaré donne le statut, ses détails passent tels
    quels (audit GEN-5 : la liste des cours gênants d'un placement refusé)."""
    code = declare_error_code("TEST_PAYLOAD_ERROR", 409, "Erreur de test.")
    response = TestClient(_app_raising(AppError("Ça coince.", code=code, details={"items": [1, 2]}))).get("/boum")
    assert response.status_code == 409
    assert response.json() == _envelope("TEST_PAYLOAD_ERROR", "Ça coince.", {"items": [1, 2]})


def test_app_error_without_message_takes_the_code_description():
    code = declare_error_code("TEST_DEFAULT_MESSAGE", 400, "Description du code.")
    response = TestClient(_app_raising(AppError(code=code))).get("/boum")
    assert response.json()["message"] == "Description du code."


def test_confirmation_required_is_409_with_the_spec():
    spec = {"title": "Cours retirés de la grille", "items": [{"key": "course:7", "label": "Maths", "choices": []}]}
    response = TestClient(_app_raising(ConfirmationRequiredError(spec))).get("/boum")
    assert response.status_code == 409
    assert response.json() == _envelope("CONFIRMATION_REQUIRED", "Cours retirés de la grille", {"confirmation_required": spec})


@pytest.mark.requires_modules("timetable_base")
def test_placement_conflict_is_409_with_conflicts_even_though_it_is_a_value_error():
    """`PlacementConflictError` hérite aussi de `ValueError` : le gestionnaire d'`AppError`, plus
    spécifique dans son MRO, l'emporte (409 et non 400), avec la liste des cours gênants."""
    from backend.app.modules.timetable_base.models.course import PlacementConflictError

    conflicts = [{"course_id": 4, "name": "Maths 6A", "pinned": False, "timeslot_id": 2, "week_type": "W",
                  "duration_minutes": 60, "resources": []}]
    response = TestClient(_app_raising(PlacementConflictError("Conflit : enseignant occupé", conflicts))).get("/boum")
    assert response.status_code == 409
    assert response.json() == _envelope("PLACEMENT_CONFLICT", "Conflit : enseignant occupé", {"conflicts": conflicts})


@pytest.mark.requires_modules("timetable_base")
def test_module_business_exception_is_mapped():
    """Exception métier déclarée par un module (code déclaré par timetable_base)."""
    from backend.app.modules.timetable_base.models.composition_mode import CompositionError

    exception = CompositionError("Composition de cours invalide.")
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == 400
    assert response.json() == _envelope("COMPOSITION_ERROR", str(exception))


@pytest.mark.parametrize("exception, expected", [
    (HTTPException(status_code=404, detail="Cours non trouvé"), (404, "NOT_FOUND", "Cours non trouvé", {})),
    (HTTPException(status_code=401, detail={"code": "NOT_AUTHENTICATED"}), (401, "NOT_AUTHENTICATED", "Vous n'êtes pas connecté.", {})),
    (HTTPException(status_code=503, detail={"code": "SERVICE_UNAVAILABLE", "message": "Base indisponible.", "slug": "a"}),
     (503, "SERVICE_UNAVAILABLE", "Base indisponible.", {"slug": "a"})),
    (HTTPException(status_code=413), (413, "PAYLOAD_TOO_LARGE", "Envoi trop volumineux.", {})),
    # Un 401 sans code n'est PAS `NOT_AUTHENTICATED` (qui renvoie l'interface à la connexion).
    (HTTPException(status_code=401, detail="Mot de passe incorrect."), (401, "UNAUTHORIZED", "Mot de passe incorrect.", {})),
])
def test_http_exception_keeps_its_code_or_gets_one_from_its_status(exception, expected):
    status, code, message, details = expected
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == status
    assert response.json() == _envelope(code, message, details)


def test_http_exception_keeps_its_headers():
    exception = HTTPException(status_code=409, detail={"code": "WRITE_TOKEN_STALE"}, headers={"X-Write-Token": "abc"})
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.headers["X-Write-Token"] == "abc"
    assert response.json()["code"] == "WRITE_TOKEN_STALE"


def test_pydantic_validation_error_lists_the_fields():
    """Erreur de Pydantic (422) : `VALIDATION_ERROR`, une phrase par champ, et `details.fields`."""
    from pydantic import BaseModel

    class Body(BaseModel):
        name: str
        quantity: int

    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/boum")
    def boum(body: Body):
        return {}

    response = TestClient(app).post("/boum", json={"quantity": "beaucoup"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["detail"] == body["message"]
    assert [(f["field"], f["label"]) for f in body["details"]["fields"]] == [("name", "name"), ("quantity", "quantity")]
    assert body["details"]["fields"][0]["message"] == "Le champ « name » est obligatoire."
    assert body["message"].splitlines() == [f["message"] for f in body["details"]["fields"]]
    assert body["details"]["errors"][0]["loc"] == ["body", "name"]


def test_integrity_error_is_400_and_does_not_leak_sql():
    """
    `str(IntegrityError)` contient la requête et ses paramètres. Journalisé, jamais renvoyé : un
    message d'erreur ne doit pas exposer le schéma de la base. Une violation qui n'est pas d'unicité
    (clé étrangère) garde le code `INTEGRITY_ERROR` et son message générique.
    """
    exception = IntegrityError(
        "INSERT INTO res_groups (name, parent_id) VALUES (?, ?)",
        {"name": "Secret", "parent_id": 999},
        Exception("FOREIGN KEY constraint failed"),
    )
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == 400
    assert response.json() == _envelope("INTEGRITY_ERROR", "Cette opération viole une contrainte d'unicité ou de référence en base.")
    assert "INSERT INTO" not in response.text
    assert "Secret" not in response.text


def test_unique_violation_is_400_with_the_declared_message_and_no_sql():
    """Règle d'unicité déclarée (`_unique`, core/models/unique.py) : reconnue par la table et les
    colonnes que donne SQLite, son message traduit, code `UNIQUE_VIOLATION` (audit GEN-6 point 2)."""
    exception = IntegrityError(
        "INSERT INTO custom_filters (user_id, resource, name) VALUES (?, ?, ?)",
        {"user_id": 1, "resource": "teachers", "name": "Mes profs"},
        Exception("UNIQUE constraint failed: custom_filters.user_id, custom_filters.resource, custom_filters.name"),
    )
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == 400
    assert response.json() == _envelope(
        "UNIQUE_VIOLATION", "Vous avez déjà un filtre de ce nom pour cette liste.",
        {"constraint": "uq_custom_filter_user_resource_name", "columns": ["user_id", "resource", "name"]},
    )
    assert "Mes profs" not in response.text and "INSERT INTO" not in response.text


def test_undeclared_unique_column_gets_a_message_from_its_label():
    """Colonne `unique=True` sans règle déclarée : message tiré du libellé du champ."""
    exception = IntegrityError("INSERT INTO res_groups (name) VALUES (?)", {"name": "Admin"},
                               Exception("UNIQUE constraint failed: res_groups.name"))
    response = TestClient(_app_raising(exception)).get("/boum")
    assert response.status_code == 400
    assert response.json()["code"] == "UNIQUE_VIOLATION"
    assert response.json()["message"] == "La valeur du champ « Nom du groupe » est déjà utilisée par un autre enregistrement."
    assert "Admin" not in response.text


def test_unexpected_exception_is_500_not_400():
    """
    Le cœur de la correction : un bug serveur doit rester un bug serveur. L'ancien `except
    Exception` des endpoints génériques renvoyait 400 « erreur de création » sur n'importe quel
    AttributeError/KeyError — le client croyait avoir mal saisi, et rien ne remontait en
    supervision.
    """
    app = _app_raising(KeyError("champ_inexistant"))
    # raise_server_exceptions=False : on veut observer la RÉPONSE HTTP, pas voir l'exception
    # remonter dans le test comme le ferait le client TestClient par défaut.
    response = TestClient(app, raise_server_exceptions=False).get("/boum")
    assert response.status_code == 500
    assert response.json() == _envelope("INTERNAL_ERROR", "Erreur interne du serveur.")
    assert "champ_inexistant" not in response.text


def test_subclass_of_a_mapped_exception_is_mapped_too():
    """
    Starlette résout par la classe la plus spécifique enregistrée : une sous-classe d'une exception
    métier hérite donc de sa traduction, sans rien à déclarer.
    """
    class DomaineSpecifiqueError(ValueError):
        pass

    response = TestClient(_app_raising(DomaineSpecifiqueError("Effectif négatif."))).get("/boum")
    assert response.status_code == 400
