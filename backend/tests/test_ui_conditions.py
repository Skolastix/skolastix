"""
Plus aucune expression JavaScript dans les définitions d'écrans — audit d'architecture du
2026-12-29, SEP-2 (architecture.md § 5.F, « Conditions d'interface déclaratives » ;
frontend/src/utils/fieldExpressions.ts).

La politique de sécurité du contenu de production interdit `new Function` : une condition écrite en
JavaScript (`"invisibleExpr": "!model.id"`) n'est plus évaluée et vaut « faux ». Toute condition
déclarée par un module — dans un `ui.json`, dans l'`info` d'un champ, dans une action ou un
assistant — est donc un booléen ou un domaine, et toute valeur calculée une référence
`{"field": "parent.id"}`. Ce test parcourt tout ce que les modules chargés déclarent.
"""
import glob
import json
from pathlib import Path

import pytest
from sqlalchemy import inspect as sa_inspect

from backend.app.core.api.generic import MODEL_MAP

BACKEND = Path(__file__).resolve().parents[1]

# Clés dont la valeur est une condition : booléen ou domaine.
CONDITION_KEYS = {"invisibleExpr", "requiredExpr", "readOnlyExpr", "invisible", "readOnly", "required"}
OPERATORS = {"=", "!=", ">", "<", ">=", "<=", "in", "not in", "like", "ilike", "any"}


def _domain_errors(domain, where: str) -> list[str]:
    if not isinstance(domain, list):
        return [f"{where} : domaine attendu, reçu {domain!r}"]
    errors = []
    for token in domain:
        if token in ("&", "|", "!"):
            continue
        if not (isinstance(token, list) and len(token) == 3 and isinstance(token[0], str) and token[1] in OPERATORS):
            errors.append(f"{where} : terme de domaine invalide {token!r}")
    return errors


def _condition_errors(value, where: str) -> list[str]:
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, str):
        return [f"{where} : expression JavaScript {value!r} (utiliser un domaine)"]
    return _domain_errors(value, where)


def _action_condition_errors(value, where: str) -> list[str]:
    if isinstance(value, dict):
        unknown = set(value) - {"domain", "min_records", "max_records"}
        errors = [f"{where} : clés inconnues {sorted(unknown)}"] if unknown else []
        if "domain" in value:
            errors += _domain_errors(value["domain"], where)
        return errors
    return _condition_errors(value, where)


def _walk(node, where: str, errors: list[str]) -> None:
    if callable(node) and not isinstance(node, type):
        try:
            node = node()
        except TypeError:
            return
    if isinstance(node, dict):
        if "expr" in node and len(node) == 1:
            errors.append(f"{where} : valeur calculée {{'expr': {node['expr']!r}}} (utiliser {{'field': …}})")
        for key, value in node.items():
            child = f"{where}.{key}"
            if callable(value) and not isinstance(value, type):
                try:
                    value = value()
                except TypeError:
                    continue
            if key in CONDITION_KEYS:
                errors.extend(_condition_errors(value, child))
            elif key == "condition":
                errors.extend(_action_condition_errors(value, child))
            elif key == "decorations" and isinstance(value, dict):
                for name, condition in value.items():
                    errors.extend(_condition_errors(condition, f"{child}.{name}"))
            _walk(value, child, errors)
    elif isinstance(node, (list, tuple)):
        for index, item in enumerate(node):
            _walk(item, f"{where}[{index}]", errors)


def test_ui_json_declares_no_javascript():
    errors: list[str] = []
    files = sorted(glob.glob(str(BACKEND / "app" / "**" / "ui.json"), recursive=True))
    assert files
    for path in files:
        _walk(json.loads(Path(path).read_text(encoding="utf-8")), Path(path).relative_to(BACKEND).as_posix(), errors)
    assert errors == []


def test_models_actions_and_wizards_declare_no_javascript():
    errors: list[str] = []
    for resource, model in MODEL_MAP.items():
        for klass in model.__mro__:
            for name, value in vars(klass).items():
                if isinstance(value, (list, dict)) and not name.startswith("__") or name == "__actions__":
                    _walk(value, f"{resource}.{name}", errors)
        mapper = getattr(model, "__mapper__", None)
        if mapper is not None:
            for prop in list(sa_inspect(model).columns) + list(mapper.relationships):
                _walk(dict(prop.info), f"{resource}.{getattr(prop, 'key', prop)}.info", errors)
        for name in getattr(model, "_extra_fields", []) or []:
            attribute = getattr(model, name, None)
            info = getattr(attribute, "info", None) or getattr(getattr(attribute, "fget", None), "info", None)
            if isinstance(info, dict):
                _walk(info, f"{resource}.{name}.info", errors)
    assert errors == []


@pytest.mark.parametrize("value, ok", [
    ([["type", "!=", "ORDER"]], True),
    (["|", ["a", "=", False], ["b", "in", [1, 2]]], True),
    (True, True),
    ("model.type !== 'ORDER'", False),
    ([["a", "===", 1]], False),
])
def test_the_checker_itself(value, ok):
    assert (_condition_errors(value, "x") == []) is ok
