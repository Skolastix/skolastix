"""
Tests pour la validation d'unicité des IDs de menu dans ui.json (voir
backend/app/core/api/ui_endpoints.py::validate_menu_ids) — condition nécessaire à la résolution d'un
chemin d'URL de navigation (ex: /timetable_root/divisions_setting/divisions_preferences_tab).
"""
import json
import os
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
