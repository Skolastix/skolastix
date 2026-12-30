"""
Tests pour le filtrage de l'arbre ui.json par droits (voir architecture.md, moteur de droits,
"Lot 4bis" filtrage du menu) — backend/app/core/api/ui_endpoints.py::filter_menu_for_user.
"""
import json
import os
import pytest
from sqlalchemy.orm import sessionmaker
from backend.app.core.models.base import Base
from backend.app.core.models import User, ResGroup, IrModelAccess, SystemSetting
from backend.app.modules.base_school.models.school import School
from backend.tests.db_test_utils import make_test_engine
from backend.app.core.api.ui_endpoints import filter_menu_for_user, validate_menu_ids
from backend.tests.db_test_utils import seed_standard_timeslot_duration

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        seed_standard_timeslot_duration(db)
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _user_with_access(db, rows):
    """rows: liste de (model, group_name, perm_read, perm_write)."""
    user = User.create(db, {"first_name": "A", "last_name": "A", "email": None})
    for model, group_name, perm_read, perm_write in rows:
        group = db.query(ResGroup).filter(ResGroup.name == group_name).first()
        if not group:
            group = ResGroup.create(db, {"name": group_name})
            group.update(db, {"user_ids": [user.id]})
        IrModelAccess.create(db, {"model": model, "group_id": group.id, "perm_read": perm_read, "perm_write": perm_write})
    return user


_TREE = [
    {"id": "root_schools", "title": "Écoles", "panels": [
        {"id": "p1", "component": "GenericList", "resourceKey": "schools"},
    ]},
    {"id": "root_courses_group", "title": "Cours", "children": [
        {"id": "courses_leaf", "title": "Liste", "panels": [
            {"id": "p2", "component": "GenericList", "resourceKey": "courses"},
        ]},
    ]},
    {"id": "root_pivot", "title": "Pas de resourceKey", "panels": [
        {"id": "p3", "component": "TimetableGrid"},
    ]},
    {"id": "root_action", "title": "Générer", "action": {"resourceKey": "courses", "actionId": "do_it"}},
    {"id": "root_gated", "title": "Réservé Admin", "groups": ["Admin Test"], "panels": [
        {"id": "p4", "component": "GenericList", "resourceKey": "schools"},
    ]},
]


class TestFilterMenuForUser:
    def test_leaf_hidden_without_read_access(self, db_session):
        user = _user_with_access(db_session, [("courses", "Lecteur Cours", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        ids = {n["id"] for n in result}
        assert "root_schools" not in ids  # pas de droit sur schools
        assert "root_courses_group" in ids  # a un droit de lecture sur courses

    @pytest.mark.requires_modules("timetable_base")  # ressource d'exemple : courses

    def test_intermediate_node_hidden_when_no_child_survives(self, db_session):
        user = _user_with_access(db_session, [("schools", "Lecteur Écoles", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        ids = {n["id"] for n in result}
        assert "root_courses_group" not in ids  # son seul enfant (courses) n'est pas lisible

    def test_panel_without_resource_key_never_gated(self, db_session):
        # Aucun droit du tout, mais un panel sans resourceKey (TimetableGrid) reste affiché.
        user = _user_with_access(db_session, [("schools", "Sans rapport", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        ids = {n["id"] for n in result}
        assert "root_pivot" in ids

    def test_readonly_flag_set_when_no_write_access(self, db_session):
        user = _user_with_access(db_session, [("schools", "Lecture seule Écoles", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        node = next(n for n in result if n["id"] == "root_schools")
        assert node["panels"][0]["access"]["readOnly"] is True

    def test_readonly_flag_false_when_write_access_granted(self, db_session):
        user = _user_with_access(db_session, [("schools", "Écriture Écoles", True, True)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        node = next(n for n in result if n["id"] == "root_schools")
        assert node["panels"][0]["access"]["readOnly"] is False

    @pytest.mark.requires_modules("timetable_base")  # ressource d'exemple : courses

    def test_action_leaf_requires_write_not_just_read(self, db_session):
        user = _user_with_access(db_session, [("courses", "Lecture seule Cours", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, set())
        ids = {n["id"] for n in result}
        assert "root_action" not in ids  # lecture seule, pas d'écriture

        user2 = _user_with_access(db_session, [("courses", "Écriture Cours", True, True)])
        result2 = filter_menu_for_user(_TREE, db_session, user2, set())
        ids2 = {n["id"] for n in result2}
        assert "root_action" in ids2

    def test_groups_tag_restricts_branch_even_with_resource_access(self, db_session):
        # Droit de lecture sur schools, mais pas membre du groupe "Admin Test" exigé par la balise.
        user = _user_with_access(db_session, [("schools", "Lecteur Écoles Large", True, False)])
        result = filter_menu_for_user(_TREE, db_session, user, group_names=set())
        ids = {n["id"] for n in result}
        assert "root_gated" not in ids

        result_admin = filter_menu_for_user(_TREE, db_session, user, group_names={"Admin Test"})
        ids_admin = {n["id"] for n in result_admin}
        assert "root_gated" in ids_admin

    @pytest.mark.requires_modules("timetable_base")  # ressource d'exemple : courses

    def test_empty_access_yields_only_panels_without_resource_key(self, db_session):
        # Sans aucun droit, seuls les panels SANS resourceKey (non gatables par nature, ex:
        # TimetableGrid) survivent — voir test_panel_without_resource_key_never_gated ci-dessus.
        user = User.create(db_session, {"first_name": "A", "last_name": "A", "email": None})
        result = filter_menu_for_user(_TREE, db_session, user, set())
        assert {n["id"] for n in result} == {"root_pivot"}


_DASHBOARD_TREE = [
    {"id": "dashboard", "title": "Tableau de bord", "panels": [
        {"id": "dashboard_panel", "component": "GenericDashboard", "tiles": [
            {"id": "schools_step", "type": "step", "resourceKey": "schools"},
            {"id": "settings_counter", "type": "counter", "resourceKey": "system_settings"},
            {"id": "admin_only", "type": "counter", "resourceKey": "schools", "groups": ["Admin Test"]},
            {"id": "static", "type": "counter"},
        ]},
    ]},
]


class TestDashboardTiles:
    """Tuiles d'un tableau de bord (architecture.md § 28.Q) : filtrées une à une, le panneau reste."""

    def test_tiles_filtered_one_by_one(self, db_session):
        user = _user_with_access(db_session, [("schools", "Lecteur Écoles Tuiles", True, False)])
        result = filter_menu_for_user(_DASHBOARD_TREE, db_session, user, set())
        tiles = result[0]["panels"][0]["tiles"]
        assert [t["id"] for t in tiles] == ["schools_step", "static"]
        with_group = filter_menu_for_user(_DASHBOARD_TREE, db_session, user, {"Admin Test"})
        assert "admin_only" in [t["id"] for t in with_group[0]["panels"][0]["tiles"]]

    def test_panel_kept_without_any_readable_tile(self, db_session):
        user = User.create(db_session, {"first_name": "A", "last_name": "A", "email": None})
        result = filter_menu_for_user(_DASHBOARD_TREE, db_session, user, set())
        assert result[0]["id"] == "dashboard"
        assert [t["id"] for t in result[0]["panels"][0]["tiles"]] == ["static"]


class TestRealUiJsonWithAdminGroup:
    def test_admin_group_sees_the_entire_real_menu_unfiltered(self, db_session):
        """L'utilisateur du groupe Admin (droits complets, sans domaine) doit voir exactement le
        même arbre que le ui.json brut — le filtrage ne doit rien retirer pour lui."""
        from backend.app.core.init_db import seed_admin_access

        seed_admin_access(db_session)
        admin_group = db_session.query(ResGroup).filter(ResGroup.name == "Admin").first()
        user = User.create(db_session, {"first_name": "Admin", "last_name": "Test", "email": None})
        admin_group.update(db_session, {"user_ids": [user.id]})

        # Arbre réel assemblé à partir des modules (voir core/modules/ui.py).
        from backend.app.core.modules.ui import assembled_ui, menus_for_output
        raw = menus_for_output(assembled_ui())
        validate_menu_ids(raw)

        filtered = filter_menu_for_user(raw, db_session, user, group_names={"Admin"})

        def count_leaves(nodes):
            total = 0
            for n in nodes:
                # Une rubrique vidée par les modules (« Établissement », children: []) n'est pas une
                # feuille : le filtrage la masque.
                if "children" in n:
                    total += count_leaves(n["children"])
                else:
                    total += 1
            return total

        assert count_leaves(filtered) == count_leaves(raw)


class TestResourceAccess:
    """GET /api/ui/access (ui_endpoints.py::resource_access) : droits par opération, lus par les
    widgets de relation pour masquer la création et l'ouverture (architecture.md § 31.E)."""

    def test_operations_follow_access_rows(self, db_session):
        from backend.app.core.api.ui_endpoints import resource_access
        user = _user_with_access(db_session, [("schools", "Lecteur Écoles", True, False)])
        result = resource_access(db_session, ["schools"], user)
        assert result == {"schools": {"read": True, "write": False, "create": False, "unlink": False}}

    def test_blank_and_duplicate_keys_ignored(self, db_session):
        from backend.app.core.api.ui_endpoints import resource_access
        user = _user_with_access(db_session, [("schools", "Lecteur Écoles", True, False)])
        assert list(resource_access(db_session, ["schools", "", "schools"], user)) == ["schools"]


class TestNestedPanels:
    """Panneaux imbriqués (architecture.md § 15) : les ressources d'un conteneur comptent pour
    l'accès à l'écran, et chacun de ses panneaux reçoit ses droits."""

    _NESTED = [{"id": "nested", "title": "Imbriqué", "panels": [
        {"id": "top", "layout": "VERTICAL", "panels": [
            {"id": "p_list", "component": "GenericList", "resourceKey": "schools"},
            {"id": "p_form", "component": "GenericForm", "resourceKey": "schools"},
        ]},
        {"id": "p_detail", "component": "GenericList", "resourceKey": "users", "role": "detail"},
    ]}]

    def test_hidden_when_a_nested_resource_is_not_readable(self, db_session):
        user = _user_with_access(db_session, [("users", "Lecteur Comptes", True, False)])
        assert filter_menu_for_user(self._NESTED, db_session, user, set()) == []

    def test_access_flags_set_inside_the_container(self, db_session):
        user = _user_with_access(db_session, [("schools", "Écriture Écoles", True, True), ("users", "Lecteur Comptes", True, False)])
        node = filter_menu_for_user(self._NESTED, db_session, user, set())[0]
        container = node["panels"][0]
        assert [p["access"]["readOnly"] for p in container["panels"]] == [False, False]
        assert node["panels"][1]["access"]["readOnly"] is True
