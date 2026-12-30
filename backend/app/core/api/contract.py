"""
Contrat de l'API publié pour l'interface (audit d'architecture SEP-3, architecture.md § 5.J).

Les types TypeScript des réponses et des corps de requête ne s'écrivent plus à la main : ils sont
générés depuis le schéma OpenAPI de l'application (`/api/openapi.json`) par `openapi-typescript`.
Le schéma complet pèse 3 Mo (1 500 routes, dont 1 470 routes génériques par ressource) : le contrat
en garde la partie que l'interface type —

- **les routes spécifiques** (tout ce qui n'est pas `/api/generic/…`) : connexion, console d'instance,
  calcul dans le navigateur, assistant IA… avec leurs paramètres, leurs corps et leurs réponses ;
- **les modèles « cœur »** (`TYPED_RESOURCES`) : le schéma de lecture (`<ressource>_ReadPayload`)
  des ressources dont l'interface manipule les enregistrements dans son propre code (la grille, la
  Fiche T) ; ajouter une ressource ici quand le front a besoin de son type ;
- **les corps communs des routes génériques** (`SHARED_SCHEMAS`) : appel de méthode, suppression
  groupée, duplication, export, `onchange`, valeurs par défaut.

Ce qui en est retiré, parce que ce n'est pas le contrat : les textes des routes (docstrings), les
titres (libellés de l'interface, qui changent sans changer le contrat), les valeurs par défaut, les
réponses d'erreur (toutes ont la même enveloppe, § 18.J, lue par `ApiError`) et les clés propres à
l'interface (`filterable`, `resource`…).

**Colonnes obligatoires.** Le schéma de lecture dit facultative toute colonne qui a une valeur par
défaut (elle peut être omise d'une création) ; le contrat la rend obligatoire et non nulle quand la
colonne n'accepte pas `null` (`nullable: false`) : une lecture complète la fournit toujours.

**Champs calculés.** Le schéma vivant les publie sans type (`Optional[Any]`) : l'interface en
déduit leur rendu, et leur donner un type changerait l'affichage d'une vingtaine de champs. Le
contrat, lui, prend le type de l'annotation de retour de leur méthode (`def display_name(self) ->
str`), comme un champ d'Odoo déclare le sien.

`python -m backend.app.core.api.contract` écrit `frontend/src/types/api.contract.json` ; `npm run
api:types` (frontend) l'appelle puis génère `api.generated.ts`. Le test `test_api_contract.py`
vérifie que le fichier commité suit le code.
"""
from __future__ import annotations

import copy
import json
import typing
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACT_PATH = REPO_ROOT / "frontend" / "src" / "types" / "api.contract.json"

# Ressources dont le schéma de lecture est typé pour l'interface (types de modules/timetable_base).
TYPED_RESOURCES = (
    "teachers", "non_teaching_staffs", "classrooms", "divisions", "timeslots", "groups", "class_parts",
    "materials", "periods", "courses", "course_classroom_requirements",
)

# Corps des routes génériques, communs à toutes les ressources.
SHARED_SCHEMAS = ("CallPayload", "BulkDeletePayload", "CopyPayload", "ExportPayload", "OnchangePayload", "DefaultsPayload")

GENERIC_PREFIX = "/api/generic/"

# Mots-clés de JSON Schema gardés dans le contrat ; les autres sont propres à l'interface.
_SCHEMA_KEYWORDS = frozenset({
    "type", "properties", "required", "items", "prefixItems", "anyOf", "oneOf", "allOf", "$ref", "enum",
    "const", "additionalProperties", "format", "description", "minItems", "maxItems", "minLength",
    "maxLength", "pattern", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "discriminator",
})
# Mots-clés dont la valeur est un dictionnaire de schémas (les clés sont des noms, pas des mots-clés).
_SCHEMA_MAPS = frozenset({"properties"})
_SCHEMA_LISTS = frozenset({"anyOf", "oneOf", "allOf", "prefixItems"})
_SCHEMA_SINGLE = frozenset({"items", "additionalProperties"})

_OPERATION_KEYS = ("operationId", "parameters", "requestBody", "responses")


def _clean_schema(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return schema
    result: dict[str, Any] = {}
    for key, value in schema.items():
        if key not in _SCHEMA_KEYWORDS:
            continue
        if key in _SCHEMA_MAPS:
            result[key] = {name: _clean_schema(item) for name, item in value.items()}
        elif key in _SCHEMA_LISTS:
            result[key] = [_clean_schema(item) for item in value]
        elif key in _SCHEMA_SINGLE:
            result[key] = _clean_schema(value)
        else:
            result[key] = value
    return result


def _clean_operation(operation: dict) -> dict:
    result: dict = {key: operation[key] for key in _OPERATION_KEYS if key in operation}
    if "parameters" in result:
        result["parameters"] = [
            {key: (_clean_schema(value) if key == "schema" else value) for key, value in parameter.items()
             if key in ("name", "in", "required", "schema")}
            for parameter in result["parameters"]
        ]
    if "requestBody" in result:
        body = result["requestBody"]
        result["requestBody"] = {
            **({"required": body["required"]} if "required" in body else {}),
            "content": {media: {"schema": _clean_schema(spec.get("schema", {}))} for media, spec in body.get("content", {}).items()},
        }
    # Réponses en succès seulement : un échec a toujours l'enveloppe d'erreur (§ 18.J).
    responses = {}
    for status, response in result.get("responses", {}).items():
        if not str(status).startswith("2"):
            continue
        content = {media: {"schema": _clean_schema(spec.get("schema", {}))} for media, spec in (response.get("content") or {}).items()}
        responses[status] = {"description": "", **({"content": content} if content else {})}
    result["responses"] = responses
    return result


def _references(node: Any, found: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            found.add(ref.rsplit("/", 1)[-1])
        for value in node.values():
            _references(value, found)
    elif isinstance(node, list):
        for value in node:
            _references(value, found)


def _model_classes() -> dict[str, type]:
    from backend.app.core.models.base import Base

    return {mapper.class_.__tablename__: mapper.class_ for mapper in Base.registry.mappers
            if hasattr(mapper.class_, "__tablename__")}


def computed_field_schema(model: type, field: str) -> Optional[dict]:
    """Type d'un champ calculé tiré de l'annotation de retour de sa méthode ; rien si elle n'est pas
    annotée ou si son type n'a pas de forme JSON."""
    from pydantic import TypeAdapter

    descriptor = next((klass.__dict__[field] for klass in model.__mro__ if field in klass.__dict__), None)
    getter = getattr(descriptor, "fget", None)
    if getter is None:
        return None
    try:
        hint = typing.get_type_hints(getter).get("return")
        if hint is None or hint is Any:
            return None
        return TypeAdapter(Optional[hint]).json_schema()
    except (NameError, TypeError):
        # Annotation illisible (nom inconnu) ou type sans forme JSON (erreurs de Pydantic, des
        # TypeError) : le champ reste sans type, comme dans le schéma vivant.
        return None


def _is_untyped(schema: dict) -> bool:
    members = schema.get("anyOf", [schema])
    return not any(("type" in member and member["type"] != "null") or "$ref" in member for member in members)


def _owned_ids_to_integers(prop: dict) -> bool:
    """Relation possédée (one2many) : la création et la modification acceptent des commandes
    (`{id?, …champs}`, § 15.J), une lecture ne renvoie que des identifiants."""
    for member in prop.get("anyOf", [prop]):
        if member.get("type") == "array" and "anyOf" in member.get("items", {}):
            member["items"] = {"type": "integer"}
            return True
    return False


def _type_read_payloads(schemas: dict) -> None:
    """Précise le schéma de lecture des ressources typées, avant nettoyage :

    - une colonne qui n'accepte pas `null` (`nullable: false`, publié par generic.py) est toujours
      présente dans une lecture complète, et jamais nulle — le schéma la dit facultative parce
      qu'elle peut être omise d'une création (valeur par défaut) ;
    - une relation possédée se lit en identifiants (ses commandes ne servent qu'à l'écriture) ;
    - un champ calculé prend le type de l'annotation de retour de sa méthode."""
    classes = _model_classes()
    for resource in TYPED_RESOURCES:
        model = classes.get(resource)
        read = schemas.get(f"{resource}_ReadPayload")
        if model is None or read is None:
            continue
        required = list(read.get("required", []))
        for name, prop in read.get("properties", {}).items():
            if prop.get("nullable") is False:
                members = [member for member in prop.get("anyOf", []) if member.get("type") != "null"]
                if len(members) == 1:
                    prop.pop("anyOf")
                    prop.update(members[0])
                if name not in required:
                    required.append(name)
            elif prop.get("parentField") and _owned_ids_to_integers(prop):
                pass
            elif _is_untyped(prop):
                published = computed_field_schema(model, name)
                if published is not None:
                    read["properties"][name] = {**published, **({"description": prop["description"]} if "description" in prop else {})}
        read["required"] = required


def loaded_module_names() -> list[str]:
    from backend.app.core.modules import loaded_modules

    return sorted(manifest.name for manifest in loaded_modules())


def build_contract(source: dict) -> dict:
    """Le contrat (document OpenAPI réduit) tiré du schéma complet de l'application."""
    paths = {
        path: {method: _clean_operation(operation) for method, operation in operations.items()}
        for path, operations in sorted(source.get("paths", {}).items())
        if not path.startswith(GENERIC_PREFIX)
    }
    all_schemas = source.get("components", {}).get("schemas", {})
    wanted = {f"{resource}_ReadPayload" for resource in TYPED_RESOURCES} | set(SHARED_SCHEMAS)
    _references(paths, wanted)
    # Fermeture : les schémas cités par les schémas retenus.
    pending = sorted(wanted)
    while pending:
        name = pending.pop()
        found: set[str] = set()
        _references(all_schemas.get(name, {}), found)
        for reference in sorted(found - wanted):
            wanted.add(reference)
            pending.append(reference)
    raw = {name: copy.deepcopy(all_schemas[name]) for name in sorted(wanted) if name in all_schemas}
    _type_read_payloads(raw)
    schemas = {name: _clean_schema(schema) for name, schema in raw.items()}
    return {
        "openapi": source.get("openapi", "3.1.0"),
        "info": {"title": "Skolastix — contrat de l'API pour l'interface", "version": "1"},
        # Modules chargés quand le contrat a été tiré : leurs champs et leurs routes y figurent.
        "x-skolastix-modules": loaded_module_names(),
        "paths": paths,
        "components": {"schemas": schemas},
    }


def render_contract() -> str:
    from backend.app.main import app

    return json.dumps(build_contract(app.openapi()), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    CONTRACT_PATH.write_text(render_contract(), encoding="utf-8")
    print(f"Écrit : {CONTRACT_PATH}")
