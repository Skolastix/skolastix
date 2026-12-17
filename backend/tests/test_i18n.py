"""
Traductions (core/i18n, plan_modularite.md § 5.8, lot 9). Les catalogues sont injectés par les tests
(`_inject`) : ces tests ne dépendent pas du contenu des fichiers `.po`, en cours de relecture.

Critère du lot 9 : deux utilisateurs d'une même base voient l'un le français, l'autre l'anglais,
écrans et rapports compris.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from backend.app.core import i18n
from backend.app.core.i18n import (
    LanguageMiddleware, _, from_accept_language, get_language, gettext, normalize, po,
    set_request_language, translate_detail, translate_tree, use_language,
)
from backend.app.models.base import Base
from backend.app.models import User
from backend.tests.db_test_utils import make_test_engine, seed_standard_timeslot_duration

EN = {
    "Enregistrer": "Save",
    "Droit « {operation} » refusé sur {tablename}.": "“{operation}” permission denied on {tablename}.",
    "Établissement": "School",
    "Liste": "List",
    "Aucun cours à afficher.": "No lessons to display.",
    "Cours": "Lesson",
    "Horaire": "Time",
    "Demi-pensionnaire": "Half-boarder",
}


@pytest.fixture
def english_catalog():
    """Catalogue anglais injecté ; les vrais fichiers sont relus après le test."""
    i18n.reset_catalogs()
    i18n._CATALOGS["en"] = dict(EN)
    i18n._FRONTEND["en"] = {"Enregistrer": "Save"}
    yield
    i18n.reset_catalogs()


class TestPoFiles:
    def test_round_trip_keeps_escapes_and_references(self):
        entries = [
            po.Entry('Il a dit « oui » et "non"', 'He said “yes” and "no"', ["a.py:3", "b.vue:7"]),
            po.Entry("Ligne 1\nLigne 2\tfin \\ fin", "Line 1\nLine 2\tend \\ end"),
            po.Entry("À relire", "To review", flags=["fuzzy"]),
        ]
        header, parsed = po.parse(po.render({"Language": "en"}, entries))
        assert header["Language"] == "en"
        assert [(e.msgid, e.msgstr, e.references) for e in parsed] == [(e.msgid, e.msgstr, e.references) for e in entries]
        assert parsed[2].fuzzy

    def test_multiline_strings_and_obsolete_entries(self):
        text = 'msgid ""\nmsgstr ""\n"Language: en\\n"\n\nmsgid "Bon"\n"jour"\nmsgstr "Hel"\n"lo"\n\n#~ msgid "Vieux"\n#~ msgstr "Old"\n'
        _, entries = po.parse(text)
        assert [(e.msgid, e.msgstr) for e in entries] == [("Bonjour", "Hello")]

    def test_fuzzy_entries_are_not_used(self, tmp_path, monkeypatch):
        path = tmp_path / "en.po"
        po.write(path, {"Language": "en"}, [po.Entry("Oui", "Yes"), po.Entry("Non", "No", flags=["fuzzy"])])
        monkeypatch.setattr(i18n, "catalog_files", lambda language: [path])
        i18n.reset_catalogs()
        try:
            assert gettext("Oui", "en") == "Yes"
            assert gettext("Non", "en") == "Non"
        finally:
            i18n.reset_catalogs()


class TestLanguage:
    def test_accept_language_takes_the_preferred_supported_language(self):
        assert from_accept_language("fr-FR,fr;q=0.9,en;q=0.8") == "fr"
        assert from_accept_language("de-DE,en-US;q=0.7,fr;q=0.3") == "en"
        assert from_accept_language("en;q=0.2, fr;q=0.9") == "fr"
        assert from_accept_language("de") is None
        assert normalize("en_GB") == "en"

    def test_default_is_the_instance_language(self):
        assert get_language() == "fr"
        with use_language("en"):
            assert get_language() == "en"
            set_request_language(None)  # compte sans langue choisie : langue de l'instance
            assert get_language() == "fr"
        assert get_language() == "fr"


class TestTranslation:
    def test_french_is_the_key_and_is_returned_unchanged(self, english_catalog):
        assert _("Enregistrer") == "Enregistrer"
        assert _("Droit « {operation} » refusé sur {tablename}.", operation="write", tablename="courses") == \
            "Droit « write » refusé sur courses."

    def test_english_with_values(self, english_catalog):
        with use_language("en"):
            assert _("Enregistrer") == "Save"
            assert _("Droit « {operation} » refusé sur {tablename}.", operation="write", tablename="courses") == \
                "“write” permission denied on courses."
            assert _("Texte sans traduction") == "Texte sans traduction"

    def test_translate_tree_only_touches_display_keys(self, english_catalog):
        menu = [{"id": "school_root", "title": "Établissement", "children": [
            {"id": "list", "title": "Liste", "resourceKey": "Liste", "listConfig": {"predefinedFilters": [{"name": "Liste"}]}},
        ]}]
        assert translate_tree(menu) is menu  # français : l'arbre assemblé est rendu tel quel
        with use_language("en"):
            translated = translate_tree(menu)
        assert translated[0]["title"] == "School"
        assert translated[0]["children"][0]["title"] == "List"
        assert translated[0]["children"][0]["resourceKey"] == "Liste"  # identifiant, jamais traduit
        assert translated[0]["children"][0]["listConfig"]["predefinedFilters"][0]["name"] == "List"
        assert menu[0]["title"] == "Établissement"  # l'arbre d'origine n'est jamais modifié

    def test_error_messages_follow_the_browser_then_the_account(self, english_catalog):
        from backend.app.core.error_handlers import register_exception_handlers

        app = FastAPI()
        app.add_middleware(LanguageMiddleware)
        register_exception_handlers(app)

        @app.get("/boum")
        def boum():
            raise ValueError("Enregistrer")

        client = TestClient(app)
        assert client.get("/boum", headers={"Accept-Language": "en-GB,en"}).json() == {"detail": "Save"}
        assert client.get("/boum", headers={"Accept-Language": "fr-FR"}).json() == {"detail": "Enregistrer"}
        assert translate_detail({"code": "X", "message": "Enregistrer"}) == {"code": "X", "message": "Enregistrer"}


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


class TestTwoUsersTwoLanguages:
    """Même base, deux comptes : l'un en français (langue de l'instance), l'autre en anglais."""

    def _users(self, db):
        from backend.app.api.ui_endpoints import PreferencesPayload, set_preferences

        french = User.create(db, {"first_name": "Anne", "last_name": "Martin", "email": None})
        english = User.create(db, {"first_name": "John", "last_name": "Smith", "email": None})
        # L'utilisateur choisit sa langue lui-même, sans droit d'écriture sur `users`.
        db.klepsydrix_user_id = english.id
        assert set_preferences(PreferencesPayload(language="en"), db, english) == {"language": "en", "languages": i18n.LANGUAGES}
        db.klepsydrix_user_id = None
        db.refresh(english)
        return french, english

    def test_unknown_language_is_refused(self, db_session):
        from fastapi import HTTPException
        from backend.app.api.ui_endpoints import PreferencesPayload, set_preferences

        user = User.create(db_session, {"first_name": "A", "last_name": "B", "email": None})
        with pytest.raises(HTTPException) as refused:
            set_preferences(PreferencesPayload(language="xx"), db_session, user)
        assert refused.value.status_code == 400

    def test_language_is_private_to_the_generic_api(self):
        from backend.app.api.generic import sqla_to_dict

        assert "language" not in sqla_to_dict(User(first_name="A", last_name="B", language="en"))

    def test_screens_follow_each_users_language(self, db_session, english_catalog):
        from backend.app.core.modules.ui import assembled_ui, menus_for_output

        french, english = self._users(db_session)
        menus = menus_for_output(assembled_ui())

        def root_titles(user):
            with use_language(None):
                set_request_language(user.language)  # comme current_db_user
                return [menu["title"] for menu in translate_tree(menus)]

        assert "Établissement" in root_titles(french)
        assert "School" in root_titles(english)

    @pytest.mark.requires_modules("timetable_base")
    def test_reports_follow_each_users_language(self, db_session, english_catalog):
        from backend.app.reports import get_report
        from backend.app.reports.base import render_html

        french, english = self._users(db_session)

        def course_list(user):
            with use_language(None):
                set_request_language(user.language)
                return render_html(get_report("course_list"), db_session, [], {})

        assert "Aucun cours à afficher." in course_list(french)
        english_html = course_list(english)
        assert "No lessons to display." in english_html
        assert "Aucun cours à afficher." not in english_html


class TestDeliveredValues:
    def test_delivered_value_is_translated_unless_changed(self, english_catalog, monkeypatch):
        monkeypatch.setattr(i18n, "_DELIVERED", {"ref_regimes": {"name": {"Demi-pensionnaire"}}})
        with use_language("en"):
            assert i18n.translate_delivered_values("ref_regimes", {"name": "Demi-pensionnaire", "display_name": "Demi-pensionnaire"}) == \
                {"name": "Half-boarder", "display_name": "Half-boarder"}
            # Saisie de l'établissement : pas une valeur livrée, rendue telle quelle.
            assert i18n.translate_delivered_values("ref_regimes", {"name": "Demi-pension (2 repas)"}) == {"name": "Demi-pension (2 repas)"}
        assert i18n.translate_delivered_values("ref_regimes", {"name": "Demi-pensionnaire"}) == {"name": "Demi-pensionnaire"}


class TestRoutes:
    def test_translations_route_is_public_and_follows_the_browser(self, english_catalog):
        from backend.app.main import app

        client = TestClient(app)
        english = client.get("/api/ui/translations", headers={"Accept-Language": "en-US"}).json()
        assert english["language"] == "en" and english["messages"] == {"Enregistrer": "Save"}
        french = client.get("/api/ui/translations", headers={"Accept-Language": "fr-FR"}).json()
        assert french["language"] == "fr" and french["messages"] == {}
        assert client.get("/api/ui/translations?lang=en").json()["language"] == "en"

    def test_new_routes_stay_out_of_the_published_schema(self):
        from backend.app.main import app

        paths = app.openapi()["paths"]
        assert not any(path.startswith(("/api/ui/translations", "/api/ui/preferences", "/api/ui/schema")) for path in paths)
