"""
Activation des modules base par base (lot 10 — specs/archive/plan_modularite.md § 4, architecture.md § 28.M,
core/modules/activation.py).

Un module désactivé dans une base n'y a plus ni menus, ni champs ajoutés aux écrans, ni droits, ni
rapports, ni API ; ses données restent, et il revient sans perte. Ces tests vérifient chacun de ces
points, puis le parcours complet par l'API.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import current_db_user, get_db
from backend.app.core.models.base import Base
from backend.app.core.modules import ModuleError, loaded_modules
from backend.app.core.modules.activation import (
    active_attribute,
    filter_openapi,
    inactive_field_names,
    inactive_modules,
    module_states,
    read_inactive,
    resource_owners,
    set_module_active,
    strip_inactive_fields,
)
from backend.app.core.modules.state import ir_modules
from backend.app.core.modules.ui import MODULE_KEY, assembled_ui
from backend.app.main import app
from backend.tests.db_test_utils import make_admin_user_override, make_test_engine

pytestmark = pytest.mark.requires_modules("timetable_french", "timetable_solver")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def _register_all_modules(db) -> None:
    """Une base « installée » : une ligne active par module chargé (comme après install_new_database)."""
    for manifest in loaded_modules():
        db.execute(ir_modules.insert().values(name=manifest.name, version=str(manifest.version), state="installed"))
    db.commit()


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        _register_all_modules(db)
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _closure(name: str) -> frozenset:
    """Un module et tous ceux qui en dépendent, directement ou non : ce qu'il faut désactiver ensemble."""
    manifests = {m.name: m for m in loaded_modules()}
    result = {name}
    changed = True
    while changed:
        changed = False
        for other, manifest in manifests.items():
            if other not in result and set(manifest.depends) & result:
                result.add(other)
                changed = True
    return frozenset(result)


class TestRules:
    def test_a_module_needed_by_an_active_module_stays_active(self, db_session):
        with pytest.raises(ModuleError, match="timetable_french"):
            set_module_active(db_session, "base_school_french", False)

    def test_dependents_first_then_the_module(self, db_session):
        set_module_active(db_session, "timetable_french", False)
        set_module_active(db_session, "base_school_french", False)
        db_session.commit()
        assert read_inactive(db_session.connection()) == {"timetable_french", "base_school_french"}

    def test_a_module_does_not_come_back_before_its_dependencies(self, db_session):
        set_module_active(db_session, "timetable_french", False)
        set_module_active(db_session, "base_school_french", False)
        with pytest.raises(ModuleError, match="base_school_french"):
            set_module_active(db_session, "timetable_french", True)
        set_module_active(db_session, "base_school_french", True)
        set_module_active(db_session, "timetable_french", True)
        assert read_inactive(db_session.connection()) == frozenset()

    def test_states_list_every_loaded_module(self, db_session):
        set_module_active(db_session, "timetable_solver", False)
        states = {s["name"]: s for s in module_states(db_session)}
        assert set(states) == {m.name for m in loaded_modules()}
        assert states["timetable_solver"]["active"] is False
        assert states["timetable_base"]["active"] is True
        assert "timetable_solver" in states["timetable_base"]["dependents"]

    def test_the_state_is_read_once_per_session(self, db_session):
        assert inactive_modules(db_session) == frozenset()
        db_session.execute(ir_modules.update().where(ir_modules.c.name == "timetable_solver").values(active=False))
        assert inactive_modules(db_session) == frozenset()  # mémorisé pour la session (une requête)
        other = TestSessionLocal()
        try:
            assert inactive_modules(other) == {"timetable_solver"}
        finally:
            other.close()


class TestRights:
    def _rows(self, db, **where):
        from backend.app.core.models.access import IrModelAccess

        table = IrModelAccess.__table__
        query = select(table)
        for key, value in where.items():
            query = query.where(table.c[key] == value)
        return db.execute(query).all()

    def test_rights_leave_and_come_back_with_the_module(self, db_session):
        from backend.app.core.modules.security import sync_rights

        sync_rights(db_session)
        assert self._rows(db_session, model="wizard_sts_exports")
        before = len(self._rows(db_session))

        set_module_active(db_session, "timetable_french", False)
        assert not self._rows(db_session, module="timetable_french")
        assert not self._rows(db_session, model="wizard_sts_exports")
        assert self._rows(db_session, model="subjects")  # les objets des autres modules gardent leurs droits

        set_module_active(db_session, "timetable_french", True)
        assert self._rows(db_session, model="wizard_sts_exports")
        assert len(self._rows(db_session)) == before


class TestScreens:
    @pytest.mark.parametrize("module", [m.name for m in loaded_modules()])
    def test_menus_assemble_without_each_module(self, module):
        inactive = _closure(module)
        tree = assembled_ui(inactive)

        def owners(nodes):
            for node in nodes:
                if isinstance(node, dict):
                    if node.get(MODULE_KEY):
                        yield node[MODULE_KEY]
                    for key in ("children", "panels"):
                        if isinstance(node.get(key), list):
                            yield from owners(node[key])

        assert not set(owners(tree)) & inactive

    def test_without_timetable_french_its_menu_and_fields_disappear(self):
        import json

        inactive = _closure("timetable_french")
        text = json.dumps(assembled_ui(inactive), ensure_ascii=False)
        assert "sts_export_action" not in text
        assert "is_excluded_from_sts" not in text
        assert "sts_export_action" in json.dumps(assembled_ui(), ensure_ascii=False)

    def test_schema_hides_resources_and_fields_of_inactive_modules(self):
        from backend.app.core.api.generic import MODEL_MAP

        schema = app.openapi()
        inactive = _closure("timetable_french")
        filtered = filter_openapi(schema, inactive)
        schemas = filtered["components"]["schemas"]
        assert "wizard_sts_exports_ReadPayload" not in schemas
        assert not any(path.startswith("/api/generic/wizard_sts_exports") for path in filtered["paths"])
        assert "is_excluded_from_sts" not in schemas["subjects_ReadPayload"]["properties"]
        assert "is_excluded_from_sts" in schema["components"]["schemas"]["subjects_ReadPayload"]["properties"]
        # Le schéma de l'instance n'est jamais modifié.
        assert "wizard_sts_exports_ReadPayload" in schema["components"]["schemas"]
        assert inactive_field_names(MODEL_MAP["subjects"], inactive) >= {"is_excluded_from_sts"}

    def test_schema_hides_routes_of_an_inactive_module(self):
        filtered = filter_openapi(app.openapi(), _closure("timetable_solver"))
        assert not any(path.startswith("/api/solver") for path in filtered["paths"])
        assert any(path.startswith("/api/generic/courses") for path in filtered["paths"])  # timetable_base, actif

    def test_setting_keys_of_an_inactive_module_are_not_published(self):
        filtered = filter_openapi(app.openapi(), _closure("base_school_french"))
        assert "SIECLE_GROUP_EXPORT_SEQ" not in filtered["components"]["schemas"]["SystemSettingKey"]["enum"]
        assert "SIECLE_GROUP_EXPORT_SEQ" in app.openapi()["components"]["schemas"]["SystemSettingKey"]["enum"]

    def test_writes_never_touch_fields_of_inactive_modules(self):
        from backend.app.core.api.generic import MODEL_MAP

        payload = {"name": "Maths", "is_excluded_from_sts": True}
        assert strip_inactive_fields(MODEL_MAP["subjects"], payload, _closure("timetable_french")) == {"name": "Maths"}
        assert strip_inactive_fields(MODEL_MAP["subjects"], payload, frozenset()) == payload

    def test_actions_declared_by_an_inactive_module_disappear(self):
        from backend.app.core.api.generic import MODEL_MAP

        teachers = MODEL_MAP["teachers"]
        assert active_attribute(teachers, "__actions__", frozenset()) == teachers.__actions__
        assert not active_attribute(teachers, "__actions__", _closure("timetable_base"), [])

    def test_reports_of_an_inactive_module_disappear(self):
        from backend.app.core.reports import REGISTRY, available_reports, report_owner

        assert report_owner("timetable_teacher") == "timetable_base"
        assert "timetable_teacher" in REGISTRY
        assert "timetable_teacher" not in available_reports(_closure("timetable_base"))
        assert "timetable_teacher" in available_reports(_closure("timetable_solver"))

    def test_every_resource_has_an_owner(self):
        from backend.app.core.api.generic import MODEL_MAP

        owners = resource_owners()
        assert set(MODEL_MAP) <= set(owners)
        assert owners["wizard_sts_exports"] == "timetable_french"


class TestApi:
    """Parcours complet : un module désactivé disparaît de l'API de la base, puis revient sans perte."""

    @pytest.fixture
    def client(self, db_session):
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

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[current_db_user] = make_admin_user_override(get_db)
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(current_db_user, None)

    def test_deactivated_module_disappears_then_comes_back(self, client, db_session):
        from backend.app.modules.base_school.models.discipline import Discipline
        from backend.app.modules.base_school.models.subject import Subject

        client.get("/api/ui/whoami")  # amorce l'administrateur de test et ses droits
        discipline = Discipline.create(db_session, {"code": "SCI", "name": "Sciences"})
        subject = Subject.create(db_session, {
            "code": "MATHS", "short_name": "MATHS", "name": "Mathématiques", "discipline_id": discipline.id, "code_nomenclature": "061300",
            "is_excluded_from_sts": True,
        })
        db_session.commit()

        set_module_active(db_session, "timetable_french", False)
        db_session.commit()

        modules = [m["name"] for m in client.get("/api/ui/modules").json()]
        assert "timetable_french" not in modules and "timetable_base" in modules
        assert "sts_export_action" not in client.get("/api/ui/menus").text
        response = client.get("/api/generic/wizard_sts_exports")
        assert response.status_code == 403
        assert "timetable_french" in response.json()["detail"]
        schema = client.get("/api/ui/schema").json()
        assert "is_excluded_from_sts" not in schema["components"]["schemas"]["subjects_ReadPayload"]["properties"]

        # Une écriture ne touche pas le champ masqué : il garde sa valeur.
        response = client.patch(f"/api/generic/subjects/{subject.id}", json={"name": "Maths", "is_excluded_from_sts": False})
        assert response.status_code == 200, response.text
        db_session.expire_all()
        assert db_session.get(Subject, subject.id).is_excluded_from_sts is True

        set_module_active(db_session, "timetable_french", True)
        db_session.commit()
        assert "sts_export_action" in client.get("/api/ui/menus").text
        assert client.get("/api/generic/wizard_sts_exports").status_code == 200

    def test_routes_and_reports_of_an_inactive_module_are_refused(self, client, db_session):
        client.get("/api/ui/whoami")
        set_module_active(db_session, "timetable_solver", False)
        db_session.commit()
        assert client.get("/api/solver/mode").status_code == 403

        for name in sorted(_closure("timetable_base") - {"timetable_base"}):
            set_module_active(db_session, name, False)
        set_module_active(db_session, "timetable_base", False)
        db_session.commit()
        names = [r["name"] for r in client.get("/api/report/registry").json()]
        assert "timetable_teacher" not in names
        assert client.get("/api/report/timetable_teacher?format=html").status_code == 403
        assert client.get("/api/generic/teachers/actions").json() == []


class TestInactiveModuleRules:
    """
    Un module désactivé dans une base n'y applique plus ses règles (audit d'architecture du
    2026-12-29, MOD-1) : ni ses contrôles `@constrains` (`CRUDMixin._run_constraints`), ni ses
    surcharges de `create`/`update`/`delete`/`copy`/`default_get` (extension.py, qui passent la
    main à la couche du dessous). Les autres bases, où il est actif, gardent ses règles.
    """

    def _deactivate(self, db, name: str) -> None:
        closure = _closure(name)
        while closure:
            # Les dépendants d'abord (set_module_active refuse l'inverse).
            leaves = {m for m in closure if not any(
                m in other.depends for other in loaded_modules() if other.name in closure and other.name != m
            )}
            for module in sorted(leaves):
                set_module_active(db, module, False)
            closure -= leaves
        db.commit()

    def _fresh(self):
        """Nouvelle session : l'état des modules est lu une fois par session."""
        return TestSessionLocal()

    def test_controls_of_an_active_module_apply(self, db_session):
        from backend.app.modules.base_school.models.school import School

        with pytest.raises(ValueError, match="UAI"):
            School.create(db_session, {"name": "Collège sans UAI"})

    def test_controls_of_an_inactive_module_are_ignored(self, db_session):
        from backend.app.modules.base_school.models.discipline import Discipline
        from backend.app.modules.base_school.models.mef import Mef
        from backend.app.modules.base_school.models.ref_grade import RefGrade
        from backend.app.modules.base_school.models.school import School
        from backend.app.modules.base_school.models.subject import Subject

        self._deactivate(db_session, "base_school_french")
        db = self._fresh()
        try:
            school = School.create(db, {"name": "Collège sans UAI"})
            discipline = Discipline.create(db, {"code": "SCI", "name": "Sciences"})
            Subject.create(db, {"code": "MATHS", "short_name": "MATHS", "name": "Mathématiques", "discipline_id": discipline.id})
            grade = RefGrade.create(db, {"name": "6EME"})
            Mef.create(db, {"school_id": school.id, "name": "6e", "ref_grade_id": grade.id})
            school.update(db, {"name": "Collège renommé"})
            db.commit()
        finally:
            db.close()

    def test_constraints_of_core_layers_still_apply(self, db_session):
        """Seules les couches du module inactif sont sautées : les contrôles des autres restent."""
        from backend.app.modules.base_school.models.ref_city import RefCity
        from backend.app.modules.base_school.models.ref_country import RefCountry

        self._deactivate(db_session, "base_school_french")
        db = self._fresh()
        try:
            country = RefCountry.create(db, {"code": "XX", "name": "Pays test"})
            RefCity.create(db, {"name": "Ville", "zip_code": "00000", "country_id": country.id})
            db.commit()
        finally:
            db.close()

    def test_write_overrides_of_an_inactive_module_hand_over_to_super(self, db_session):
        from backend.app.modules.base_school.models.ref_city import RefCity
        from backend.app.modules.base_school.models.ref_country import RefCountry

        france = RefCountry.create(db_session, {"code": "FR", "name": "France"})
        db_session.commit()
        # Actif : `RefCityFrench.create` (et `default_get`) placent la ville en France.
        assert RefCity.create(db_session, {"name": "Lyon", "zip_code": "69001"}).country_id == france.id
        assert RefCity.default_get(db_session, {}).get("country_id") == france.id
        db_session.commit()

        self._deactivate(db_session, "base_school_french")
        db = self._fresh()
        try:
            assert RefCity.create(db, {"name": "Genève", "zip_code": "1200"}).country_id is None
            assert RefCity.default_get(db, {}).get("country_id") is None
            db.commit()
        finally:
            db.close()

    def test_inactive_sts_protection_lets_delete_through(self, db_session):
        """Surcharges `delete` d'une extension (timetable_french/models/sts_compliance.py)."""
        from sqlalchemy import update

        from backend.app.modules.timetable_base.models.modality import Modality

        modality = Modality.create(db_session, {"code": "CG", "name": "Cours", "long_name": "Cours général"})
        db_session.execute(update(Modality).where(Modality.id == modality.id).values(is_sts_compliant=True))
        db_session.commit()
        db_session.expire_all()
        with pytest.raises(ValueError, match="STS-web"):
            db_session.get(Modality, modality.id).delete(db_session)
        db_session.rollback()

        self._deactivate(db_session, "timetable_french")
        db = self._fresh()
        try:
            db.get(Modality, modality.id).delete(db)
            db.commit()
        finally:
            db.close()
