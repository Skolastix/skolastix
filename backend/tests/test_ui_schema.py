"""
Schéma des `ui.json` (audit d'architecture GEN-4, architecture.md § 28.R) : tous les `ui.json` des
modules le suivent, une clé inconnue ou une faute de frappe empêche le démarrage avec un message
clair, et le JSON Schema publié (d'où viennent les types TypeScript des écrans) suit les modèles.
"""
import json
from pathlib import Path

import pytest

from backend.app.core.modules.manifest import ModuleError
from backend.app.core.modules.ui import UiSchemaError, assemble
from backend.app.core.modules.ui_schema import SCHEMA_PATH, render_json_schema, validate_operation, validate_ui_tree

APP_DIR = Path(__file__).resolve().parents[1] / "app"
MODULE_UI_FILES = sorted((APP_DIR / "modules").glob("*/ui.json"))


def _screen(panel: dict) -> list:
    return [{"path": "$", "insert": [{"id": "root", "title": "Racine", "children": [
        {"id": "screen", "title": "Écran", "panels": [{"id": "p", "component": "GenericForm", "resourceKey": "x", **panel}]},
    ]}]}]


def test_every_module_ui_json_follows_the_schema():
    # Chaque fichier, même d'un module que l'instance de test ne charge pas : ses opérations ont une
    # forme valide…
    assert MODULE_UI_FILES
    for path in MODULE_UI_FILES:
        operations = json.loads(path.read_text(encoding="utf-8"))
        for operation in operations:
            assert validate_operation(operation, path.parent.name) == [], path
    # … et l'arbre assemblé de tous les modules chargés suit le schéma.
    from backend.app.core.modules.ui import assembled_ui

    assert validate_ui_tree(assembled_ui()) == []


def test_committed_json_schema_is_up_to_date():
    assert SCHEMA_PATH.read_text(encoding="utf-8") == render_json_schema(), (
        "ui.schema.json périmé : lancer `npm run api:types` (frontend) et commiter le résultat."
    )


def test_unknown_key_fails_with_the_path_and_a_suggestion():
    tree = _screen({"listConfig": {"editableInLine": True}})
    with pytest.raises(UiSchemaError) as error:
        assemble([("mon_module", tree)])
    message = str(error.value)
    assert "module « mon_module »" in message
    assert "« screen »" in message and "« p »" in message and "listConfig" in message
    assert "clé inconnue « editableInLine »" in message
    assert "Vouliez-vous dire « editableInline » ?" in message
    assert "Clés permises :" in message


@pytest.mark.parametrize("old", ["string", "overrideLabel"])
def test_removed_synonyms_name_the_canonical_key(old):
    tree = _screen({"formConfig": {"fields": [{"id": "g", "type": "group", old: "Identité", "children": ["name"]}]}})
    with pytest.raises(UiSchemaError, match=f"la clé « {old} » n'existe plus, écrire « label »"):
        assemble([("mon_module", tree)])


def test_field_label_may_be_null_but_not_a_number():
    ok = _screen({"formConfig": {"fields": [{"key": "notes", "label": None}]}})
    assemble([("mon_module", ok)])
    bad = _screen({"formConfig": {"fields": [{"key": "notes", "label": 3}]}})
    with pytest.raises(UiSchemaError, match="label"):
        assemble([("mon_module", bad)])


def test_malformed_domain_is_refused():
    tree = _screen({"listConfig": {"decorations": {"muted": [["state", "==", "past"]]}}})
    with pytest.raises(UiSchemaError, match="decorations › muted"):
        assemble([("mon_module", tree)])


def test_unknown_operation_key_fails_before_applying():
    with pytest.raises(ModuleError, match="clé d'opération inconnue « pnael ».*« panel »"):
        assemble([("mon_module", [{"pnael": "base.x", "remove": True}])])


def test_error_names_the_module_that_introduced_it():
    # La colonne fautive est ajoutée par un autre module que celui de l'écran : le chemin nomme
    # l'écran (module « base »), la dernière ligne le module qui a écrit la faute.
    base = _screen({"component": "GenericList", "listConfig": {"columns": {"a": {"visibleByDefault": True}}}})
    extension = [{"panel": "base.p", "collection": "columns", "insert": {"b": {"visibleByDefaut": True}}}]
    with pytest.raises(UiSchemaError) as error:
        assemble([("base", base), ("extension", extension)])
    assert str(error.value).endswith("(erreur introduite par le ui.json du module « extension »)")


def test_no_ui_json_uses_a_removed_synonym():
    for path in MODULE_UI_FILES:
        text = path.read_text(encoding="utf-8")
        assert '"string":' not in text and '"overrideLabel":' not in text, path


def _nested_screen(container: dict) -> list:
    return [{"path": "$", "insert": [{"id": "root", "title": "Racine", "children": [
        {"id": "screen", "title": "Écran", "layout": "HORIZONTAL", "panels": [
            container, {"id": "bottom", "component": "GenericList", "resourceKey": "y", "role": "detail"},
        ]},
    ]}]}]


def test_container_panel_is_accepted_and_reachable_by_id():
    """Panneaux imbriqués (architecture.md § 15) : un conteneur porte `layout` et `panels`, et un
    module peut viser un panneau qu'il contient par son id."""
    tree = _nested_screen({"id": "top", "layout": "VERTICAL", "panels": [
        {"id": "left", "component": "GenericList", "resourceKey": "x"},
        {"id": "right", "component": "GenericForm", "resourceKey": "x"},
    ]})
    result = assemble([("mon_module", tree)])
    container = result[0]["children"][0]["panels"][0]
    assert [p["id"] for p in container["panels"]] == ["left", "right"]
    from backend.app.core.modules.ui import iter_panels
    assert [p["id"] for p in iter_panels(result[0]["children"][0]["panels"])] == ["left", "right", "bottom"]


@pytest.mark.parametrize("container, message", [
    ({"id": "top", "component": "GenericList", "panels": [{"id": "a", "component": "GenericForm"}]}, "jamais les deux"),
    ({"id": "top"}, "jamais les deux ni aucun"),
    ({"id": "top", "resourceKey": "x", "panels": [{"id": "a", "component": "GenericForm"}]}, "ni ressource"),
])
def test_malformed_container_is_refused(container, message):
    with pytest.raises(UiSchemaError) as error:
        assemble([("mon_module", _nested_screen(container))])
    assert message in str(error.value)


@pytest.mark.parametrize("action, ok", [
    ({"id": "open", "label": "Ouvrir la fiche", "open": "current"}, True),
    ({"id": "assign", "label": "Affecter", "method": "rpc_assign"}, True),
    ({"id": "both", "label": "?", "method": "rpc_assign", "open": "new"}, False),
    ({"id": "none", "label": "?"}, False),
])
def test_row_action_calls_a_method_or_opens_the_row(action, ok):
    """Actions par ligne : `method` ou `open` (lot 6 de proposition_pre_rentree.md), jamais les deux."""
    tree = _screen({"component": "GenericList", "listConfig": {"rowActions": [action]}})
    if ok:
        assemble([("mon_module", tree)])
    else:
        with pytest.raises(UiSchemaError, match="« method », soit « open »"):
            assemble([("mon_module", tree)])
