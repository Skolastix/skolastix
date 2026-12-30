"""
Contrat typé de l'API (audit d'architecture SEP-3, architecture.md § 5.J) : le contrat commité
(`frontend/src/types/api.contract.json`, d'où viennent les types TypeScript de l'interface) suit le
code du serveur, et le contrat lui-même dit ce qu'il promet.

En cas d'échec du premier test : `npm run api:types` dans `frontend/`, puis commiter le résultat.
"""
import json

import pytest

from backend.app.core.api.contract import (
    CONTRACT_PATH,
    GENERIC_PREFIX,
    SHARED_SCHEMAS,
    TYPED_RESOURCES,
    build_contract,
    loaded_module_names,
    render_contract,
)


def _committed() -> dict:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def test_committed_contract_is_up_to_date():
    committed = _committed()
    if committed.get("x-skolastix-modules") != loaded_module_names():
        # Passe « sans module » de la CI (§ 28.D) : le contrat est tiré avec tous les modules.
        pytest.skip("contrat tiré avec d'autres modules que ceux de cette instance")
    assert render_contract() == CONTRACT_PATH.read_text(encoding="utf-8"), (
        "Contrat de l'API périmé : lancer `npm run api:types` (frontend) et commiter le résultat."
    )


def test_contract_keeps_specific_routes_and_core_models_only():
    from backend.app.main import app

    contract = build_contract(app.openapi())
    assert contract["paths"], "aucune route spécifique"
    assert not [path for path in contract["paths"] if path.startswith(GENERIC_PREFIX)]
    schemas = contract["components"]["schemas"]
    for resource in TYPED_RESOURCES:
        assert f"{resource}_ReadPayload" in schemas
    for name in SHARED_SCHEMAS:
        assert name in schemas
    # Les clés propres à l'interface, les titres et les défauts ne font pas partie du contrat.
    used = set()
    for schema in schemas.values():
        _schema_keywords(schema, used)
    assert not used & {"title", "filterable", "ui_type", "default", "resource", "nullable"}


def _schema_keywords(node, found: set) -> None:
    """Mots-clés employés par un schéma (les noms de propriétés ne sont pas des mots-clés)."""
    if isinstance(node, list):
        for item in node:
            _schema_keywords(item, found)
    elif isinstance(node, dict):
        found.update(node)
        for key, value in node.items():
            if key == "properties":
                for item in value.values():
                    _schema_keywords(item, found)
            elif key not in ("enum", "const", "required"):
                _schema_keywords(value, found)


def test_computed_fields_are_typed_from_their_annotation():
    # `display_name` est déclaré `-> str` (models/base.py) : le contrat le type, le schéma vivant non
    # (il pilote le rendu des champs, voir contract.py).
    teachers = _committed()["components"]["schemas"]["teachers_ReadPayload"]["properties"]
    assert teachers["display_name"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    # Dérive relevée par l'audit : `Teacher.name` était déclaré au front, il n'existe pas.
    assert "name" not in teachers
    courses = _committed()["components"]["schemas"]["courses_ReadPayload"]
    assert courses["properties"]["weighted_duration_minutes"]["anyOf"][0] == {"type": "integer"}
    # Champ calculé stocké (architecture.md § 5.I) : une colonne non nulle, toujours lue.
    assert courses["properties"]["unassigned_classroom_count"] == {"type": "integer"}
    assert "unassigned_classroom_count" in courses["required"]


def test_solver_result_body_is_typed():
    schemas = _committed()["components"]["schemas"]
    body = schemas["SolverResultBody"]
    assert set(body["required"]) == {"schedule", "id_by_index"}
    assert {"lease_id", "engine_version", "step", "course_ids", "keep_lease", "cancelled"} <= set(body["properties"])
    operation = _committed()["paths"]["/api/solver/{kind}/result"]["post"]
    assert operation["requestBody"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/SolverResultBody"}
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/SolverResultResponse"}


def test_no_free_dict_request_body_left():
    """Plus aucun corps de requête en `dict` libre (audit SEP-3) : chaque corps est un modèle nommé."""
    from backend.app.main import app

    free = []
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            for media in (operation.get("requestBody") or {}).get("content", {}).values():
                if "$ref" not in media.get("schema", {}):
                    free.append(f"{method.upper()} {path}")
    assert not free, free


def test_call_payload_arguments_are_json_values():
    schema = _committed()["components"]["schemas"]["CallPayload"]["properties"]
    assert schema["args"]["anyOf"][0]["items"] == {"$ref": "#/components/schemas/JsonValue"}
