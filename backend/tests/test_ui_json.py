"""
Tests pour la validation d'unicité des IDs de menu dans ui.json (voir
backend/app/core/api/ui_endpoints.py::validate_menu_ids) — condition nécessaire à la résolution d'un
chemin d'URL de navigation (ex: /timetable_root/courses_setting/courses_constraints_tab).
"""
import pytest

from backend.app.core.api.ui_endpoints import validate_menu_ids


class TestValidateMenuIds:
    def test_raises_on_duplicate_sibling_ids(self):
        tree = [
            {"id": "root_a", "children": [
                {"id": "child_1"},
                {"id": "child_1"},
            ]}
        ]
        with pytest.raises(ValueError, match="dupliqué"):
            validate_menu_ids(tree)

    def test_allows_same_id_reused_at_different_parents(self):
        # Deux frères de PARENTS différents peuvent partager un id sans ambiguïté pour la
        # résolution d'un chemin complet (chaque niveau n'est comparé qu'à ses propres frères).
        tree = [
            {"id": "root_a", "children": [{"id": "leaf"}]},
            {"id": "root_b", "children": [{"id": "leaf"}]},
        ]
        validate_menu_ids(tree)

    def test_no_duplicates_passes_silently(self):
        tree = [
            {"id": "root_a", "children": [{"id": "child_1"}, {"id": "child_2"}]},
            {"id": "root_b"},
        ]
        validate_menu_ids(tree)


class TestRealUiJson:
    def test_real_ui_json_has_no_duplicate_sibling_ids(self):
        # L'arbre réel est désormais assemblé à partir du ui.json de chaque module (voir
        # core/modules/ui.py) : c'est lui, et non plus un fichier unique, qu'on vérifie.
        from backend.app.core.modules.ui import assembled_ui, menus_for_output
        data = menus_for_output(assembled_ui())
        validate_menu_ids(data)

    def test_module_hue_only_on_menu_roots_and_from_the_palette(self):
        # Teinte de module (architecture.md § 30, « Une couleur par module ») : `borderColor` se
        # pose sur une racine du menu, par un NOM de la palette contrôlée de tokens.css — jamais un
        # code libre (contrastes non garantis), jamais sur une entrée plus profonde (une seule
        # teinte par module). Le frontend retomberait sinon en silence sur l'ardoise.
        from backend.app.core.modules.ui import assembled_ui, menus_for_output
        allowed = {"teal", "slate", "violet", "raspberry"}
        data = menus_for_output(assembled_ui())
        bad = [f"{n.get('id')}: {n['borderColor']!r}" for n in data if "borderColor" in n and n["borderColor"] not in allowed]
        assert not bad, bad

        def deeper(nodes, depth):
            for node in nodes or []:
                if isinstance(node, dict):
                    if depth > 0 and "borderColor" in node:
                        yield node.get("id")
                    yield from deeper(node.get("children"), depth + 1)
        assert list(deeper(data, 0)) == []

    def test_default_screens_are_unique_and_show_their_resource(self):
        # Écran de référence d'une ressource (`defaultFor`, services/screens.ts::screenForResource) :
        # un seul par ressource — sinon l'ordre du menu trancherait de nouveau en silence —, sur une
        # feuille qui montre vraiment cette ressource dans l'un de ses panneaux.
        from backend.app.core.modules.ui import assembled_ui, menus_for_output
        data = menus_for_output(assembled_ui())
        owners: dict[str, list[str]] = {}
        wrong: list[str] = []

        def resources_of(panels):
            for panel in panels or []:
                if isinstance(panel, dict):
                    if panel.get("resourceKey"):
                        yield panel["resourceKey"]
                    yield from resources_of(panel.get("panels") or panel.get("children"))

        def walk(nodes):
            for node in nodes or []:
                if not isinstance(node, dict):
                    continue
                shown = set(resources_of(node.get("panels")))
                for resource in node.get("defaultFor") or []:
                    owners.setdefault(resource, []).append(node["id"])
                    if resource not in shown:
                        wrong.append(f"{node['id']} ne montre pas {resource}")
                walk(node.get("children"))
        shown_by: dict[str, list[str]] = {}

        def count(nodes):
            for node in nodes or []:
                if isinstance(node, dict):
                    for resource in set(resources_of(node.get("panels"))):
                        shown_by.setdefault(resource, []).append(node["id"])
                    count(node.get("children"))
        walk(data)
        count(data)
        assert not wrong, wrong
        assert {resource: ids for resource, ids in owners.items() if len(ids) > 1} == {}
        from backend.app.core.modules import loaded_modules
        if "timetable_preparation" in {manifest.name for manifest in loaded_modules()}:
            # Écran déclaré par timetable_preparation (absent de la passe « socle » de la CI).
            assert owners.get("services") == ["services_list_setting"]
        assert owners.get("divisions") == ["divisions_setting"]
        # Une ressource montrée par plusieurs écrans désigne le sien : l'ordre du menu ne tranche plus.
        assert sorted(resource for resource, ids in shown_by.items() if len(ids) > 1 and resource not in owners) == []

    def test_every_screen_target_exists(self):
        # Les tuiles du tableau de bord (et tout élément qui ouvre un écran) le désignent par l'id
        # de sa feuille de menu (`"screen": "teachers_setting"`). Aplatir un menu (retirer un
        # sous-niveau « Liste ») change cet id : sans ce test, la tuile n'ouvrirait plus rien.
        from backend.app.core.modules.ui import assembled_ui, menus_for_output
        data = menus_for_output(assembled_ui())

        screens, targets = set(), []

        def walk(node):
            if isinstance(node, dict):
                if node.get("panels") and node.get("id"):
                    screens.add(node["id"])
                if isinstance(node.get("screen"), str):
                    targets.append(node["screen"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(data)
        assert targets, "aucune cible d'écran trouvée : le test ne vérifie plus rien"
        assert not [t for t in targets if t not in screens]

    def test_every_form_field_exists_in_its_resource(self):
        # Un champ de formulaire dont la clé n'existe pas dans le schéma de sa ressource est ignoré
        # SANS AUCUN message par la fiche (frontend form/formLayout.ts::buildLayoutTree) : constaté sur
        # « Classes concernées » des contraintes 2 à 2, déclaré `divisions` au lieu de
        # `division_ids` et donc absent de l'écran — impossible de limiter une contrainte à
        # certaines classes depuis l'interface.
        from backend.app.core.api.generic import MODEL_MAP, make_pydantic_model
        from backend.app.core.modules.ui import assembled_ui

        forms = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("component") == "GenericForm" and node.get("resourceKey") \
                        and (node.get("formConfig") or {}).get("fields"):
                    forms.append((node["id"], node["resourceKey"], node["formConfig"]["fields"]))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        def keys(fields):
            for field in fields:
                if isinstance(field, str):
                    yield field
                elif isinstance(field, dict):
                    if field.get("type") in ("notebook", "page", "group"):
                        yield from keys(field.get("children", []))
                    elif "key" in field and field.get("type") not in ("panel", "separator", "newline"):
                        yield field["key"]

        walk(assembled_ui())
        assert forms, "aucun formulaire trouvé : le test ne vérifie plus rien"
        missing = []
        for panel_id, resource, fields in forms:
            properties = make_pydantic_model(MODEL_MAP[resource], include_id=True).model_json_schema()["properties"]
            missing += [f"{panel_id} ({resource}) : {key}" for key in keys(fields) if key not in properties]
        assert not missing, "\n".join(missing)

    def test_every_list_column_exists_in_its_resource(self):
        # Même piège que pour les formulaires : une colonne de liste (listConfig.columns) dont la
        # clé n'existe pas dans le schéma de sa ressource disparaît sans message (constaté sur la
        # colonne « Classes concernées » de la liste des contraintes 2 à 2, déclarée `divisions`).
        from backend.app.core.api.generic import MODEL_MAP, make_pydantic_model
        from backend.app.core.modules.ui import assembled_ui

        lists = []

        def walk(node):
            if isinstance(node, dict):
                columns = (node.get("listConfig") or {}).get("columns")
                if node.get("component") == "GenericList" and node.get("resourceKey") in MODEL_MAP \
                        and isinstance(columns, dict):
                    lists.append((node["id"], node["resourceKey"], list(columns)))
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(assembled_ui())
        assert lists, "aucune liste à colonnes déclarées : le test ne vérifie plus rien"
        missing = []
        for panel_id, resource, keys in lists:
            properties = make_pydantic_model(MODEL_MAP[resource], include_id=True).model_json_schema()["properties"]
            missing += [f"{panel_id} ({resource}) : {key}" for key in keys if key not in properties]
        assert not missing, "\n".join(missing)
