"""
Mécanisme de modules (voir specs/archive/plan_modularite.md, architecture.md § 28) : manifeste et ordre de
chargement, extension de modèle (`ModelExtension`), assemblage des écrans et des rapports.

La liste des modules est figée pour un processus : le module de démonstration
(`module_fixtures/demo_extension`) n'est jamais chargé dans le processus de la suite, mais dans un
processus séparé, avec sa propre configuration d'instance.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml
from sqlalchemy import ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from backend.app.core.modules import ModelExtension, ModuleError, ordered_names, resolve_order
from backend.app.core.modules.manifest import read_manifest
from backend.app.core.modules.ui import assemble, clean_for_output
from backend.app.core.models.base import CRUDMixin, constrains, exposed

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "module_fixtures"


# ---------------------------------------------------------------------------------------------
# Manifeste et ordre de chargement
# ---------------------------------------------------------------------------------------------

def _write_module(base: Path, name: str, manifest: dict) -> Path:
    path = base / name
    path.mkdir(parents=True)
    (path / "__manifest__.py").write_text(repr(manifest), encoding="utf-8")
    (path / "__init__.py").write_text("", encoding="utf-8")
    return path


class TestManifestAndOrder:
    def test_manifest_is_read_without_executing_code(self, tmp_path):
        path = _write_module(tmp_path, "m1", {"name": "m1", "version": "1.2.0", "depends": ["base"]})
        manifest = read_manifest(path)
        assert manifest.name == "m1" and str(manifest.version) == "1.2.0" and manifest.depends == ("base",)

    @pytest.mark.parametrize("content, message", [
        ({"name": "m1"}, "manquante"),
        ({"name": "autre", "version": "1.0"}, "nomme"),
        ({"name": "m1", "version": "1.0", "colour": "red"}, "inconnue"),
        ({"name": "m1", "version": "pas une version"}, "version invalide"),
        ({"name": "m1", "version": "1.0", "depends": "base"}, "liste"),
    ])
    def test_invalid_manifests_are_refused(self, tmp_path, content, message):
        path = _write_module(tmp_path, "m1", content)
        with pytest.raises(ModuleError, match=message):
            read_manifest(path)

    def _manifests(self, tmp_path, specs: dict):
        return {
            name: read_manifest(_write_module(tmp_path, name, {"name": name, "version": "1.0", "depends": deps}))
            for name, deps in specs.items()
        }

    def test_dependencies_come_first_and_order_ignores_list_order(self, tmp_path):
        available = self._manifests(tmp_path, {"c": ["b"], "b": ["a"], "a": [], "z": ["a"]})
        order_1 = [m.name for m in resolve_order(["c", "z"], available)]
        order_2 = [m.name for m in resolve_order(["z", "c"], available)]
        assert order_1 == order_2 == ["a", "b", "z", "c"]

    def test_missing_dependency_names_the_module(self, tmp_path):
        available = self._manifests(tmp_path, {"b": ["a"]})
        with pytest.raises(ModuleError, match="« a » introuvable.*« b »"):
            resolve_order(["b"], available)

    def test_cycle_is_refused(self, tmp_path):
        available = self._manifests(tmp_path, {"a": ["b"], "b": ["a"]})
        with pytest.raises(ModuleError, match="circulaires"):
            resolve_order(["a"], available)

    def test_field_places(self):
        assert ordered_names(["a", "b", "c", "x", "y"], {"x": "a", "y": None}) == ["a", "x", "b", "c", "y"]
        # Une extension peut se placer après le champ d'une autre, appliquée avant elle.
        assert ordered_names(["a", "b", "x", "y"], {"x": "a", "y": "x"}) == ["a", "x", "y", "b"]


# ---------------------------------------------------------------------------------------------
# Extension de modèle, sur une base déclarative isolée (aucun effet sur les vrais modèles)
# ---------------------------------------------------------------------------------------------

class _IsoBase(DeclarativeBase, CRUDMixin):
    pass


class Gadget(_IsoBase):
    __tablename__ = "gadgets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=True)

    def describe(self, prefix="", **kwargs):
        return f"{prefix}{self.code}"

    def shout(self, **kwargs):
        return self.describe(**kwargs).upper()

    @classmethod
    def make(cls, code, **kwargs):
        return cls(code=code)


class Owner(_IsoBase):
    __tablename__ = "owners"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)


class GadgetSerial(ModelExtension):
    __extends__ = Gadget

    serial = mapped_column(String(20), nullable=True, info={"label": "Série", "after": "code"})
    owner_id = mapped_column(ForeignKey("owners.id", ondelete="SET NULL"), nullable=True, info={"after": "serial"})
    owner = relationship("Owner", info={"after": None})

    @exposed(info={"after": None})
    @property
    def tagged(self):
        return f"{self.code}#{self.serial}"

    def describe(self, prefix="", **kwargs):
        return super().describe(prefix=prefix, **kwargs) + f"/{self.serial}"

    @classmethod
    def make(cls, code, **kwargs):
        instance = super().make(code, **kwargs)
        instance.serial = "S-" + code
        return instance


class GadgetColor(ModelExtension):
    __extends__ = Gadget

    color = mapped_column(String(20), nullable=True, info={"after": "serial"})

    def describe(self, prefix="", **kwargs):
        return "[" + super().describe(prefix=prefix, **kwargs) + "]"


class TestModelExtension:
    def test_same_class_object_with_added_columns(self):
        assert "serial" in Gadget.__table__.columns and "color" in Gadget.__table__.columns
        assert "owner" in Gadget.__mapper__.relationships
        assert "tagged" in Gadget._extra_fields

    def test_super_chain_stacks_extensions_in_load_order(self):
        gadget = Gadget(code="g1", serial="s1")
        # Material → GadgetColor → GadgetSerial → méthode d'origine
        assert gadget.describe(prefix=">") == "[>g1/s1]"
        # Une méthode d'origine non surchargée voit la chaîne complète.
        assert gadget.shout() == "[G1/S1]"
        assert Gadget.make("g2").serial == "S-g2"

    def test_columns_are_persisted(self):
        # Écriture par la table plutôt que par une Session : les écouteurs globaux de Session du
        # projet (mode exclusif) supposent les tables de l'application, absentes de cette base isolée.
        from sqlalchemy import select
        engine = create_engine("sqlite:///:memory:")
        _IsoBase.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(Gadget.__table__.insert().values(code="g3", serial="s3", color="red"))
            row = connection.execute(select(Gadget.__table__.c.color).where(Gadget.serial == "s3")).one()
        assert row.color == "red"

    def test_schema_order_follows_declared_places(self):
        from backend.app.core.modules import field_order

        columns = [c.name for c in Gadget.__table__.columns]
        assert ordered_names(columns, field_order(Gadget))[:5] == ["id", "code", "serial", "color", "owner_id"]

    def _extend(self, body: str):
        namespace = {"ModelExtension": ModelExtension, "Gadget": Gadget, "mapped_column": mapped_column,
                     "String": String, "constrains": constrains}
        exec(textwrap.dedent(body), namespace)

    def test_rule_1_required_column_refused(self):
        with pytest.raises(ModuleError, match="règle 1"):
            self._extend('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    weight = mapped_column(String(5), nullable=False, info={"after": None})
            ''')

    def test_rule_2_override_must_relay_kwargs(self):
        with pytest.raises(ModuleError, match="règle 2"):
            self._extend('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    def describe(self, prefix=""):
                        return prefix
            ''')

    def test_rule_3_and_5_no_duplicate_or_redefined_field(self):
        with pytest.raises(ModuleError, match="règle 3"):
            self._extend('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    serial = mapped_column(String(5), nullable=True, info={"after": None})
            ''')
        with pytest.raises(ModuleError, match="règle 5"):
            self._extend('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    name = mapped_column(String(5), nullable=True, info={"after": None})
            ''')

    def test_rule_4_field_must_declare_its_place(self):
        with pytest.raises(ModuleError, match="règle 4"):
            self._extend('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    weight = mapped_column(String(5), nullable=True)
            ''')


# ---------------------------------------------------------------------------------------------
# Assemblage des écrans
# ---------------------------------------------------------------------------------------------

BASE_TREE = [{"path": "$", "insert": [
    {"id": "root", "title": "Racine", "children": [
        {"id": "teachers", "title": "Enseignants", "panels": [
            {"id": "teachers_list", "component": "GenericList", "resourceKey": "teachers",
             "listConfig": {"columns": {"last_name": {}, "email": {}}}},
            {"id": "teachers_form", "component": "GenericForm", "resourceKey": "teachers",
             "formConfig": {"fields": [
                 "code",
                 {"id": "group_contact", "type": "group", "label": "Contact", "children": [{"key": "email"}, "phone"]},
             ]}},
            {"id": "rooms_form", "component": "GenericForm", "resourceKey": "rooms"},
        ]},
        {"id": "rooms", "title": "Salles", "panels": []},
    ]},
]}]


def _tree(*operations):
    return clean_for_output(assemble([("base", BASE_TREE), ("mod", list(operations))]))


def _teachers(tree):
    return tree[0]["children"][0]


class TestUiAssembly:
    def test_without_operations_output_is_the_input(self):
        tree = _tree()
        assert tree == BASE_TREE[0]["insert"] or _teachers(tree)["panels"][1]["formConfig"]["fields"][1].get("id") is None
        # Les id des groupes de champs ne sortent pas ; les champs courts restent courts.
        fields = _teachers(tree)["panels"][1]["formConfig"]["fields"]
        assert fields[0] == "code" and "id" not in fields[1] and fields[1]["children"][1] == "phone"

    def test_insert_and_attributes_on_fields(self):
        tree = _tree(
            {"panel": "base.teachers_form", "after_field": "email", "insert": [{"key": "badge"}]},
            {"panel": "base.teachers_form", "field": "phone", "attributes": {"required": True}},
            {"panel": "base.teachers_form", "into": "group_contact", "insert": ["fax"]},
        )
        children = _teachers(tree)["panels"][1]["formConfig"]["fields"][1]["children"]
        assert children == [{"key": "email"}, {"key": "badge"}, {"key": "phone", "required": True}, "fax"]

    def test_move_and_remove_field(self):
        tree = _tree(
            {"panel": "base.teachers_form", "field": "code", "move": {"after_field": "phone"}},
            {"panel": "base.teachers_form", "field": "email", "remove": True},
        )
        fields = _teachers(tree)["panels"][1]["formConfig"]["fields"]
        assert fields[0]["children"] == ["phone", "code"]

    def test_menu_operations(self):
        tree = _tree(
            {"menu": "base.root", "after": "teachers", "insert": [{"id": "new", "title": "Nouveau", "panels": []}]},
            {"menu": "base.teachers", "attributes": {"title": "Professeurs"}},
            {"menu": "base.rooms", "move": {"into": "base.root", "before": "teachers"}},
            {"path": "$", "insert": [{"id": "second_root", "title": "Second", "children": []}]},
        )
        assert [c["id"] for c in tree[0]["children"]] == ["rooms", "teachers", "new"]
        assert tree[0]["children"][1]["title"] == "Professeurs"
        assert tree[1]["id"] == "second_root"

    def test_list_column_insert_and_jsonpath_multiple(self):
        tree = _tree(
            {"panel": "base.teachers_list", "collection": "columns", "after": "last_name", "insert": {"badge": {}}},
            {"path": "$..panels[?@.resourceKey=='teachers']", "multiple": True, "attributes": {"width": "50%"}},
        )
        panels = _teachers(tree)["panels"]
        assert list(panels[0]["listConfig"]["columns"]) == ["last_name", "badge", "email"]
        assert panels[0]["width"] == panels[1]["width"] == "50%"
        assert "__module__" not in json.dumps(tree)

    def test_column_insert_into_the_columns_of_a_relational_widget(self):
        # Colonnes d'un widget relationnel (`widgetParams.columns`, liste de `{"key": …}`) visées par
        # un chemin : insertion après l'ancre, par sa clé (proposition_widgets_relationnels.md § 3.2).
        base = [{"path": "$", "insert": [{"id": "root", "title": "Racine", "panels": [
            {"id": "teachers_form", "component": "GenericForm", "resourceKey": "teachers", "formConfig": {"fields": [
                {"key": "line_ids", "widgetParams": {"columns": [{"key": "discipline_id"}, {"key": "notes"}]}}]}}]}]}]
        tree = clean_for_output(assemble([("base", base), ("mod", [
            {"panel": "base.teachers_form", "path": "$..[?@.key=='line_ids'].widgetParams.columns",
             "after": "discipline_id", "insert": [{"key": "duration_minutes"}]}])]))
        columns = tree[0]["panels"][0]["formConfig"]["fields"][0]["widgetParams"]["columns"]
        assert [c["key"] for c in columns] == ["discipline_id", "duration_minutes", "notes"]

    def test_removed_column_on_a_list_without_columns(self):
        # Retirer une colonne (`hidden: true`) ne fait pas des colonnes une liste blanche : un module
        # peut le faire sur une liste qui ne décrit pas les siennes (GenericList.vue garde les autres).
        base = [{"path": "$", "insert": [{"id": "root", "title": "Racine", "panels": [
            {"id": "subjects_list", "component": "GenericList", "resourceKey": "subjects"}]}]}]
        tree = clean_for_output(assemble([("base", base), ("mod", [
            {"panel": "base.subjects_list", "collection": "columns", "insert": {"budget_ids": {"hidden": True}}}])]))
        assert tree[0]["panels"][0]["listConfig"] == {"columns": {"budget_ids": {"hidden": True}}}
        # Ajouter une colonne visible à cette même liste masquerait toutes les autres : refusé.
        with pytest.raises(ModuleError, match="ne décrit pas ses colonnes"):
            assemble([("base", base), ("mod", [
                {"panel": "base.subjects_list", "collection": "columns", "insert": {"budget_ids": {}}}])])

    @pytest.mark.parametrize("operation, message", [
        ({"menu": "base.nowhere", "attributes": {"title": "x"}}, "introuvable"),
        ({"menu": "nowhere", "attributes": {"title": "x"}}, "qualifié"),
        ({"path": "$..panels[?@.resourceKey=='teachers']", "attributes": {"x": 1}}, "multiple"),
        ({"path": "$[0].children[1]", "attributes": {"x": 1}}, "position"),
        ({"panel": "base.rooms_form", "after_field": "code", "insert": ["x"]}, "ne décrit pas ses champs"),
        ({"panel": "base.teachers_form", "after_field": "unknown", "insert": ["x"]}, "introuvable"),
        ({"menu": "base.teachers", "attributes": {"panels": []}}, "contenus"),
        ({"menu": "base.root", "insert": [{"id": "teachers", "title": "Doublon", "panels": []}]}, "voisins"),
    ])
    def test_errors_prevent_startup(self, operation, message):
        with pytest.raises(ModuleError, match=message):
            _tree(operation)

    def test_menus_with_a_sequence_are_ordered_whatever_the_module_order(self):
        # Une rubrique dont toutes les entrées portent une `sequence` : chaque module y place la sienne
        # sans connaître les autres, l'ordre ne dépend plus de celui des opérations.
        base = [{"path": "$", "insert": [{"id": "root", "title": "Racine", "children": [
            {"id": "group", "title": "Rubrique", "sequence": 20, "children": [
                {"id": "b", "title": "B", "sequence": 20, "panels": []}]},
            {"id": "first", "title": "Premier", "sequence": 10, "panels": []},
        ]}]}]
        tree = clean_for_output(assemble([
            ("base", base),
            ("mod", [{"menu": "base.group", "insert": [{"id": "c", "title": "C", "sequence": 30, "panels": []}]},
                     {"menu": "base.group", "insert": [{"id": "a", "title": "A", "sequence": 10, "panels": []}]}]),
        ]))
        assert [c["id"] for c in tree[0]["children"]] == ["first", "group"]
        assert [c["id"] for c in tree[0]["children"][1]["children"]] == ["a", "b", "c"]
        # Sans `sequence` nulle part, l'ordre des opérations reste celui d'avant.
        assert [c["id"] for c in _tree()[0]["children"]] == ["teachers", "rooms"]

    @pytest.mark.parametrize("child, message", [
        ({"id": "c", "title": "C", "panels": []}, "soit tous en ont une"),
        ({"id": "c", "title": "C", "sequence": "30", "panels": []}, "est un entier"),
    ])
    def test_sequence_is_all_or_nothing_and_an_integer(self, child, message):
        base = [{"path": "$", "insert": [{"id": "group", "title": "Rubrique", "children": [
            {"id": "a", "title": "A", "sequence": 10, "panels": []}]}]}]
        with pytest.raises(ModuleError, match=message):
            assemble([("base", base), ("mod", [{"menu": "base.group", "insert": [child]}])])

    def test_tiles_follow_the_same_sequence_rule_as_menus(self):
        # Même règle et même fonction que les menus : tri à l'assemblage, tout ou rien.
        base = [{"path": "$", "insert": [{"id": "home", "title": "Accueil", "panels": [
            {"id": "dashboard_panel", "component": "GenericDashboard", "tiles": [
                {"id": "rooms", "type": "step", "title": "Salles", "sequence": 50}]}]}]}]
        tree = clean_for_output(assemble([
            ("base", base),
            ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles", "insert": [
                {"id": "school", "type": "step", "title": "Établissement", "sequence": 10}]}]),
        ]))
        assert [t["id"] for t in tree[0]["panels"][0]["tiles"]] == ["school", "rooms"]
        with pytest.raises(ModuleError, match="tuiles portent une « sequence », sauf « late »"):
            assemble([("base", base), ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles",
                                                "insert": [{"id": "late", "type": "counter", "title": "x"}]}])])

    def test_tiles_are_inserted_by_other_modules_and_checked(self):
        # Tableau de bord (architecture.md § 28.Q) : un module crée le panneau et ses tuiles, un
        # autre y insère les siennes par la collection `tiles` ; la clé interne ne sort pas.
        base = [{"path": "$", "insert": [{"id": "home", "title": "Accueil", "panels": [
            {"id": "dashboard_panel", "component": "GenericDashboard", "tiles": [
                {"id": "school", "type": "step", "title": "Établissement"}]}]}]}]
        tree = clean_for_output(assemble([
            ("base", base),
            ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles", "insert": [
                {"id": "unplaced", "type": "counter", "title": "Cours non placés"}]}]),
        ]))
        tiles = tree[0]["panels"][0]["tiles"]
        assert [t["id"] for t in tiles] == ["school", "unplaced"]
        assert "__module__" not in json.dumps(tree)
        with pytest.raises(ModuleError, match="deux tuiles"):
            assemble([("base", base), ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles",
                                                 "insert": [{"id": "school", "type": "counter"}]}])])
        with pytest.raises(ModuleError, match="« id » et un « type »"):
            assemble([("base", base), ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles",
                                                 "insert": [{"id": "sans_type"}]}])])
        with pytest.raises(ModuleError, match="contenus"):
            assemble([("base", base), ("mod", [{"panel": "base.dashboard_panel", "attributes": {"tiles": []}}])])
        with pytest.raises(ModuleError, match="balise de droits"):
            assemble([("base", base), ("mod", [{"panel": "base.dashboard_panel", "collection": "tiles",
                                                 "insert": [{"id": "stats", "type": "stats", "groups": [{"value": 1}]}]}])])

    def test_target_removed_by_another_module_is_named(self):
        with pytest.raises(ModuleError, match="supprimé par le module « mod »"):
            assemble([
                ("base", BASE_TREE),
                ("mod", [{"menu": "base.rooms", "remove": True}]),
                ("other", [{"menu": "base.rooms", "attributes": {"title": "x"}}]),
            ])


# ---------------------------------------------------------------------------------------------
# Sans module supplémentaire, rien ne change ; tout fichier de modèle est bien importé
# ---------------------------------------------------------------------------------------------

class TestDefaultInstance:
    def test_only_loaded_modules_extend_real_models(self):
        """Sans module supplémentaire, rien ne change : seules les extensions des modules chargés
        par l'instance s'appliquent (jamais celles des modules de test)."""
        import backend.app.core.models  # noqa: F401
        from backend.app.core.modules import loaded_modules
        from backend.app.core.modules.extension import APPLIED
        from backend.app.core.models.base import Base

        mapped = {mapper.class_ for mapper in Base.registry.mappers}
        loaded = {m.name for m in loaded_modules()}
        for target in mapped & set(APPLIED):
            assert {module for module, _ in APPLIED[target]} <= loaded, target

    def test_every_model_wizard_or_report_file_is_imported(self):
        """Un fichier oublié dans un __init__.py serait ignoré sans erreur : on le détecte ici."""
        import backend.app.core.models  # noqa: F401
        from backend.app.core.modules import loaded_modules

        markers = {"Base", "TransientModel", "ModelExtension", "ReportDef"}
        roots = [REPO_ROOT / "backend" / "app" / "core" / "models", REPO_ROOT / "backend" / "app" / "core" / "reports"]
        roots += [m.path for m in loaded_modules()]
        missing = []
        for root in roots:
            for path in root.rglob("*.py"):
                if "migrations" in path.parts or path.name in ("hooks.py", "routes.py", "__manifest__.py"):
                    continue
                tree = ast.parse(path.read_text(encoding="utf-8"))
                defines = any(
                    (isinstance(node, ast.ClassDef) and any(getattr(b, "id", getattr(b, "attr", None)) in markers for b in node.bases))
                    or (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "ReportDef")
                    for node in ast.walk(tree)
                )
                if not defines or path.name == "base.py":
                    continue
                relative = path.relative_to(REPO_ROOT).with_suffix("")
                dotted = ".".join(relative.parts)
                if dotted.endswith(".__init__"):
                    dotted = dotted[: -len(".__init__")]
                if dotted not in sys.modules:
                    missing.append(dotted)
        assert not missing, f"Fichiers jamais importés par un module : {missing}"


# ---------------------------------------------------------------------------------------------
# Critère du lot 1 : un module de test étend un modèle, un écran et un rapport (processus séparé)
# ---------------------------------------------------------------------------------------------

CHECK_SCRIPT = r'''
import json
from fastapi import Depends
from fastapi.testclient import TestClient

from backend.app.core.init_db import init_prod_data
init_prod_data()

from backend.app.core.database import SessionLocal, current_db_user, get_db
from backend.app.main import app
from backend.app.modules.timetable_base.models.material import Material
from backend.app.core.models.user import User
from backend.app.core.models.access import ResGroup

db = SessionLocal()
user = User.create(db, {"first_name": "T", "last_name": "T", "email": "t@t"})
admin = db.query(ResGroup).filter(ResGroup.name == "Admin").one()
admin.update(db, {"user_ids": [user.id]})
db.commit()
user_id = user.id
db.close()

def override(db=Depends(get_db)):
    db.skolastix_user_id = user_id
    return db.get(User, user_id)

app.dependency_overrides[current_db_user] = override
result = {}
with TestClient(app) as client:
    client.headers.update({"X-Skolastix-Database": "timetable"})
    schema = app.openapi()["components"]["schemas"]
    result["material_fields"] = list(schema["materials_ReadPayload"]["properties"])
    result["teacher_fields"] = list(schema["teachers_ReadPayload"]["properties"])
    result["student_fields"] = list(schema["students_ReadPayload"]["properties"])
    created = client.post("/api/generic/materials", json={"code": "M1", "name": "Valise", "quantity": 1, "serial_number": "SN1"})
    result["create"] = created.status_code
    mid = created.json()["id"]
    result["bad_serial"] = client.patch(f"/api/generic/materials/{mid}", json={"serial_number": "X1"}).status_code
    updated = client.patch(f"/api/generic/materials/{mid}", json={"name": "  Valise pro  "}).json()
    result["updated_name"] = updated["name"]
    result["full_label"] = updated["full_label"]
    menus = client.get("/api/ui/menus").json()
    result["menus"] = json.dumps(menus, ensure_ascii=False)
    school = client.post("/api/generic/schools", json={"uai": "0000001A", "name": "Collège"}).json()
    client.post("/api/generic/teachers", json={"code": "T1", "last_name": "Martin", "school_id": school["id"]})
    result["report"] = client.get("/api/report/timetable_teacher", params={"format": "html"}).text
    # Critère du lot 5 : sans timetable_preparation, on saisit des cours sans horaires de service.
    discipline = client.post("/api/generic/disciplines", json={"code": "D1", "name": "Disc"}).json()
    subject = client.post("/api/generic/subjects", json={"code": "S1", "name": "Sujet", "short_name": "S", "discipline_id": discipline["id"]}).json()
    course = client.post("/api/generic/courses", json={"subject_id": subject["id"], "duration_minutes": 60, "school_id": school["id"]})
    result["course_status"] = course.status_code
    result["service_fields"] = list(schema["services_ReadPayload"]["properties"])
    result["course_fields"] = list(schema["courses_ReadPayload"]["properties"])
    result["ping"] = client.get("/api/demo_extension/ping").json()
    result["server_modules"] = client.get("/api/ui/modules").json()
    from backend.app.modules.demo_extension import hooks
    result["started"] = len(hooks.STARTED)
print("RESULT=" + json.dumps(result, ensure_ascii=False))
'''


@pytest.fixture(scope="module")
def demo_module_run(tmp_path_factory):
    workdir = tmp_path_factory.mktemp("demo_module")
    (workdir / "db").mkdir()
    config = yaml.safe_load((REPO_ROOT / "instance.example.yaml").read_text(encoding="utf-8")) or {}
    config["database"] = {"backend": "sqlite", "directory": str(workdir / "db")}
    config["secret_key"] = "tests-only-not-a-secret"
    config["modules"] = ["timetable_base", "demo_extension"]
    config["modules_paths"] = [str(FIXTURES)]
    config.pop("logging", None)
    config_path = workdir / "instance.yaml"
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    process = subprocess.run(
        [sys.executable, "-c", CHECK_SCRIPT], cwd=REPO_ROOT, capture_output=True, text=True,
        env={**os.environ, "SKOLASTIX_CONFIG": str(config_path)},
    )
    lines = [line for line in process.stdout.splitlines() if line.startswith("RESULT=")]
    assert process.returncode == 0 and lines, process.stdout[-3000:] + process.stderr[-5000:]
    return json.loads(lines[-1][len("RESULT="):])


class TestDemoModule:
    def test_model_extended(self, demo_module_run):
        fields = demo_module_run["material_fields"]
        assert fields.index("serial_number") == fields.index("code") + 1
        assert "full_label" in fields
        teacher_fields = demo_module_run["teacher_fields"]
        assert teacher_fields.index("badge_number") == teacher_fields.index("email") + 1

    def test_crud_goes_through_extension(self, demo_module_run):
        assert demo_module_run["create"] == 200
        assert demo_module_run["bad_serial"] == 400
        assert demo_module_run["updated_name"] == "Valise pro"
        assert demo_module_run["full_label"] == "Valise pro (SN1)"

    def test_screen_extended(self, demo_module_run):
        menus = demo_module_run["menus"]
        assert '"key": "badge_number"' in menus
        found = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("id") == "teachers_form":
                    found.append(node)
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(json.loads(menus))
        flat = json.dumps(found[0]["formConfig"]["fields"], ensure_ascii=False)
        assert '"key": "email", "readOnly": false, "required": true' in flat
        assert flat.index('"email"') < flat.index('"badge_number"') < flat.index('"email_diffusion_authorized"')
        assert "Matériels et badges" in menus and "demo_setting" in menus
        assert "__module__" not in menus

    def test_report_extended(self, demo_module_run):
        assert "Martin" in demo_module_run["report"]
        assert "[module de démonstration]" in demo_module_run["report"]

    def test_student_form_without_french_fields(self, demo_module_run):
        """Critère du lot 4 : sans base_school_french, la fiche élève n'a plus ses champs français."""
        fields = demo_module_run["student_fields"]
        assert "last_name" in fields
        assert not {"national_id", "ine_bea", "elenoet", "siecle_id"} & set(fields)
        assert "epp_id" not in demo_module_run["teacher_fields"]

    def test_courses_and_services_without_planning(self, demo_module_run):
        """Critère du lot 5 : sans timetable_preparation, cours et services se saisissent sans horaires."""
        assert demo_module_run["course_status"] == 200, demo_module_run["course_status"]
        assert "weekly_duration_full_class_minutes" not in demo_module_run["service_fields"]
        assert "weighting_coefficient_id" not in demo_module_run["course_fields"]
        assert "teacher_ids" in demo_module_run["service_fields"]

    def test_routes_and_hooks(self, demo_module_run):
        assert demo_module_run["ping"] == {"module": "demo_extension"}
        assert [m["name"] for m in demo_module_run["server_modules"]] == ["base_school", "timetable_base", "demo_extension"]
        assert demo_module_run["started"] == 1


class TestSystemSettingDeclarations:
    """Clés de paramètres système déclarées par les modules (specs/archive/plan_modularite.md § 5.12)."""

    def test_order_follows_declared_places_across_modules(self):
        import backend.app.core.models  # noqa: F401
        from backend.app.core.modules import loaded_modules
        from backend.app.core.models.system_setting import declared_settings

        all_keys = [d.key for d in declared_settings()]
        loaded = {m.name for m in loaded_modules()}
        # Clés du socle lui-même (ex. DATA_IMPORT_MAX_ROWS, import générique) : déclarées avant tout
        # module, donc en tête ; l'ordre des clés des modules se vérifie sans elles.
        core_keys = [d.key for d in declared_settings() if d.module.startswith("backend.app.core.")]
        assert all_keys[:len(core_keys)] == core_keys
        assert "DATA_IMPORT_MAX_ROWS" in core_keys
        # Clés des modules venus après l'ancienne énumération (llm_base) : en fin de liste.
        llm_keys = [k for k in all_keys if k.startswith("LLM_")]
        keys = [k for k in all_keys if k not in llm_keys and k not in core_keys]
        if "llm_base" in loaded:
            assert llm_keys == ["LLM_ENDPOINT", "LLM_API_KEY", "LLM_MODEL", "LLM_DAILY_TOKEN_QUOTA"]
            assert all_keys[-len(llm_keys):] == llm_keys
        if {"base_school_french", "timetable_preparation"} <= loaded:
            # Même ordre que l'ancienne énumération fermée du socle, plus les deux paramètres de la
            # demi-pension (timetable_base), placés après ceux de la grille horaire, et l'effectif
            # par défaut d'un groupe de spécialité (timetable_preparation), après la mutualisation.
            assert keys == [
                "STANDARD_TIMESLOT_DURATION", "FIRST_DAY_OF_THE_WEEK",
                "HOUR_MORNING_BREAK_START_MINUTES_AFTER_MIDNIGHT", "HOUR_AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT",
                "PUBLIC_DISPLAY_HOURS_BY_SEQUENCE", "CLASS_EVALUATION_MODE", "HALF_BOARD_BALANCE",
                "DIVISION_PART_NAME_HAS_DIV_CODE", "DIVISION_PART_NAME_HAS_SUBJECT_CODE",
                "DIVISION_PART_NAME_SEPARATOR", "DIVISION_PART_NAME_NUMBER_FORMAT", "GROUP_NAME_HAS_DIV_CODE",
                "GROUP_NAME_HAS_SUBJECT_CODE", "GROUP_NAME_SEPARATOR", "GROUP_NAME_NUMBER_FORMAT",
                "MUTUALIZE_REDUCED_GROUPS_WITHOUT_ALIGNMENT", "SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS", "SCHOOL_YEAR",
                "SIECLE_GROUP_EXPORT_SEQ",
            ]
        assert "SCHOOL_YEAR" in keys  # base_school
        if "timetable_base" in loaded:
            assert "STANDARD_TIMESLOT_DURATION" in keys

    def test_undeclared_key_is_refused(self):
        from sqlalchemy.orm import sessionmaker
        from backend.app.core.models.base import Base
        from backend.app.core.models.system_setting import SystemSetting
        from backend.tests.db_test_utils import make_test_engine

        engine = make_test_engine()
        Base.metadata.create_all(bind=engine)
        # Mode système assumé : base de test en mémoire.
        db = sessionmaker(bind=engine)()
        try:
            with pytest.raises(ValueError, match="aucun module ne le déclare"):
                SystemSetting.create(db, {"key": "NOT_A_SETTING", "value": "x"})
        finally:
            db.close()
            Base.metadata.drop_all(bind=engine)


class TestReviewRegressions:
    """Défauts trouvés en relecture du mécanisme (17 décembre 2026)."""

    def test_multiple_remove_removes_every_target(self):
        tree = [{"path": "$", "insert": [{"id": "root", "title": "R", "children": [
            {"id": "a", "title": "a", "tag": "x", "panels": []}, {"id": "b", "title": "b", "panels": []},
            {"id": "c", "title": "c", "tag": "x", "panels": []}, {"id": "d", "title": "d", "panels": []},
        ]}]}]
        result = clean_for_output(assemble([("base", tree), ("mod", [{"path": "$..[?@.tag=='x']", "multiple": True, "remove": True}])]))
        assert [c["id"] for c in result[0]["children"]] == ["b", "d"]

    def test_plain_attribute_cannot_replace_a_column(self):
        with pytest.raises(ModuleError, match="règle 5"):
            exec(textwrap.dedent('''
                class Bad(ModelExtension):
                    __extends__ = Gadget
                    def code(self, **kwargs):
                        return 1
            '''), {"ModelExtension": ModelExtension, "Gadget": Gadget})

    def test_rebuild_sqlite_table_keeps_foreign_keys_of_other_tables(self, tmp_path):
        from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, create_engine, inspect, text
        from backend.app.core.models.base import sqlite_foreign_keys_suspended
        from backend.app.core.modules.schema import rebuild_sqlite_table

        engine = create_engine(f"sqlite:///{tmp_path / 'fk.db'}")
        metadata = MetaData()
        parent = Table("parent", metadata, Column("id", Integer, primary_key=True), Column("name", String(10)))
        Table("child", metadata, Column("id", Integer, primary_key=True), Column("parent_id", ForeignKey("parent.id", ondelete="CASCADE")))
        metadata.create_all(engine)
        with engine.begin() as c:
            c.execute(text("INSERT INTO parent (id, name) VALUES (1, 'p')"))
            c.execute(text("INSERT INTO child (id, parent_id) VALUES (1, 1)"))
        # Clés étrangères appliquées (audit BACK-7) : recréer la table effacerait les enfants par
        # leur ON DELETE CASCADE — refusé, plutôt qu'une perte silencieuse.
        with engine.begin() as c, pytest.raises(RuntimeError, match="sqlite_foreign_keys_suspended"):
            rebuild_sqlite_table(c, parent)
        with sqlite_foreign_keys_suspended(engine) as c, c.begin():
            rebuild_sqlite_table(c, parent)
        with engine.connect() as c:
            assert [fk["referred_table"] for fk in inspect(c).get_foreign_keys("child")] == ["parent"]
            assert c.execute(text("SELECT name FROM parent")).scalar() == "p"
            assert c.execute(text("SELECT parent_id FROM child")).scalar() == 1
            assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1  # rétablies en rendant la connexion


class TestEnsureConfigFormats:
    def _setup(self, tmp_path, text):
        from backend.app.core.modules.manifest import read_manifest  # noqa: F401
        modules_dir = tmp_path / "mods"
        modules_dir.mkdir()
        for name, extra in (("timetable_base", {}), ("timetable_french", {"extracted_from": {"module": "timetable_base", "version": "1.1.0"}})):
            path = modules_dir / name
            path.mkdir()
            (path / "__manifest__.py").write_text(repr({"name": name, "version": "1.0", **extra}), encoding="utf-8")
            (path / "__init__.py").write_text("", encoding="utf-8")
        config = tmp_path / "instance.yaml"
        config.write_text(text, encoding="utf-8")
        return config, modules_dir

    @pytest.mark.parametrize("text", [
        "modules: [timetable_base]\nmodules_acknowledged: [timetable_base]\n",
        "modules:\n- timetable_base\nmodules_acknowledged:\n- timetable_base\n",
    ])
    def test_flow_and_unindented_lists(self, tmp_path, text):
        from backend.app.core.modules.instance_file import ensure_modules_line

        config, modules_dir = self._setup(tmp_path, text)
        ensure_modules_line(config, modules_dir)
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        assert data["modules"] == ["timetable_base", "timetable_french"]
        assert "timetable_french" in data["modules_acknowledged"]
