"""
Traductions (core/i18n, specs/archive/plan_modularite.md § 5.8, lot 9). Les catalogues sont injectés par les tests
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
    LanguageMiddleware,
    _,
    from_accept_language,
    get_language,
    gettext,
    normalize,
    set_request_language,
    translate_detail,
    translate_tree,
    use_language,
)
from backend.app.core.models import User
from backend.app.core.models.base import Base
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
    yield
    i18n.reset_catalogs()


def _write_po(path, entries, language="en"):
    """entries : [(texte, traduction, drapeaux)]"""
    from babel.messages.catalog import Catalog

    from backend.app.core.i18n.extract import write_catalog

    catalog = Catalog(locale=language, header_comment="", fuzzy=False)
    for msgid, msgstr, flags in entries:
        catalog.add(msgid, msgstr, locations=[("a.py", 3)], flags=flags)
    write_catalog(path, catalog)


class TestPluralsAndContexts:
    """ngettext / pgettext (specs/archive/plan_traductions.md, étape 6) : règle du pluriel lue dans le `.po`."""

    @pytest.fixture
    def plural_catalog(self, tmp_path, monkeypatch):
        from babel.messages.catalog import Catalog

        from backend.app.core.i18n.extract import write_catalog

        catalog = Catalog(locale="en", header_comment="", fuzzy=False)
        catalog.add(("{count} cours", "{count} cours"), ("{count} lesson", "{count} lessons"), locations=[("a.py", 1)])
        catalog.add("Ouvrir", "Open", context="menu", locations=[("a.py", 2)])
        catalog.add("Ouvrir", "Start", context="session", locations=[("a.py", 3)])
        catalog.add(("{count} élève", "{count} élèves"), ("{count} pupil", "{count} pupils"), locations=[("a.py", 4)],
                    flags=["fuzzy"])
        path = tmp_path / "en.po"
        write_catalog(path, catalog)
        monkeypatch.setattr(i18n, "catalog_files", lambda language: [path])
        i18n.reset_catalogs()
        yield
        i18n.reset_catalogs()

    def test_french_follows_the_french_rule_without_catalog(self, plural_catalog):
        from backend.app.core.i18n import ngettext

        assert [ngettext("{count} élève", "{count} élèves", n, count=n) for n in (0, 1, 2)] == \
            ["0 élève", "1 élève", "2 élèves"]

    def test_english_follows_the_rule_of_its_catalog(self, plural_catalog):
        from backend.app.core.i18n import ngettext

        with use_language("en"):
            assert [ngettext("{count} cours", "{count} cours", n, count=n) for n in (0, 1, 2)] == \
                ["0 lessons", "1 lesson", "2 lessons"]
            # Traduction « à relire » : non utilisée, texte source avec la règle du français.
            assert ngettext("{count} élève", "{count} élèves", 2, count=2) == "2 élèves"

    def test_contexts_tell_apart_two_meanings_of_one_text(self, plural_catalog):
        from backend.app.core.i18n import pgettext

        assert pgettext("menu", "Ouvrir") == "Ouvrir"
        with use_language("en"):
            assert (pgettext("menu", "Ouvrir"), pgettext("session", "Ouvrir")) == ("Open", "Start")
            assert _("Ouvrir") == "Ouvrir"  # sans contexte : rien à traduire

    def test_a_text_translated_while_modules_load_does_not_block(self, monkeypatch):
        """Un module importé pendant le chargement d'un catalogue peut traduire un texte à l'import."""
        def files(language):
            assert _("Enregistrer") == "Enregistrer"  # appel imbriqué : rendu tel quel
            return []
        monkeypatch.setattr(i18n, "catalog_files", files)
        i18n.reset_catalogs()
        try:
            with use_language("en"):
                assert _("Enregistrer") == "Enregistrer"
        finally:
            i18n.reset_catalogs()


class TestFormats:
    """Formats d'affichage (core/i18n, étape 7 du plan des traductions) : français inchangé, autres
    langues au format standard (Babel). Les modèles de durée sont injectés comme une traduction."""

    @pytest.fixture
    def english(self):
        i18n.reset_catalogs()
        i18n._CATALOGS["en"] = {"{h}h": "{h}h", "{h}h{m}": "{h}h{m}"}
        yield
        i18n.reset_catalogs()

    def test_french_keeps_the_current_conventions(self):
        from datetime import date, datetime

        from backend.app.core.i18n import format_date, format_datetime, format_duration, format_number, format_time

        assert (format_time(510), format_time(510, pad_hour=False), format_time(None)) == ("08h30", "8h30", "")
        assert (format_duration(90), format_duration(120), format_duration(120, show_zero_minutes=True)) == ("1h30", "2h", "2h00")
        assert format_date(date(2026, 12, 17)) == "17/12/2026"
        assert format_datetime(datetime(2026, 12, 17, 15, 47)) == "17/12/2026 à 15h47"
        assert format_number(1234.5) == "1234.5"

    def test_english_uses_standard_formats(self, english):
        from datetime import date, datetime

        from backend.app.core.i18n import format_date, format_datetime, format_duration, format_number, format_time

        with use_language("en"):
            assert (format_time(510), format_time(510, pad_hour=False)) == ("08:30", "8:30")
            assert (format_duration(90), format_duration(120)) == ("1h30", "2h")
            assert format_date(date(2026, 12, 17)) == "17/12/2026"
            assert format_datetime(datetime(2026, 12, 17, 15, 47)) == "17/12/2026, 15:47"
            assert format_number(1234.5) == "1,234.5"


class TestPoFiles:
    """Fichiers `.po` lus, écrits et fusionnés par Babel (specs/archive/plan_traductions.md, étape 3)."""

    def test_round_trip_keeps_escapes_and_references(self, tmp_path):
        from backend.app.core.i18n.extract import read_catalog

        path = tmp_path / "en.po"
        _write_po(path, [
            ('Il a dit « oui » et "non"', 'He said “yes” and "no"', ()),
            ("Ligne 1\nLigne 2\tfin \\ fin", "Line 1\nLine 2\tend \\ end", ()),
            ("À relire", "To review", ("fuzzy",)),
        ])
        catalog = read_catalog(path, "en")
        assert catalog['Il a dit « oui » et "non"'].string == 'He said “yes” and "no"'
        assert catalog["Ligne 1\nLigne 2\tfin \\ fin"].string == "Line 1\nLine 2\tend \\ end"
        assert catalog["À relire"].fuzzy
        assert path.read_text(encoding="utf-8").splitlines()[2] == '"Project-Id-Version: Skolastix\\n"'

    def test_fuzzy_entries_are_not_used(self, tmp_path, monkeypatch):
        path = tmp_path / "en.po"
        _write_po(path, [("Oui", "Yes", ()), ("Non", "No", ("fuzzy",))])
        monkeypatch.setattr(i18n, "catalog_files", lambda language: [path])
        i18n.reset_catalogs()
        try:
            assert gettext("Oui", "en") == "Yes"
            assert gettext("Non", "en") == "Non"
        finally:
            i18n.reset_catalogs()

    def _update(self, tmp_path, monkeypatch, found, existing):
        """Lance `extract.update` sur des catalogues temporaires : {module: [(texte, traduction, drapeaux)]}."""
        from backend.app.core.i18n import extract

        paths = {module: tmp_path / module / "en.po" for module in set(found) | set(existing)}
        for module, entries in existing.items():
            _write_po(paths[module], entries)
        monkeypatch.setattr(extract, "collect", lambda: {
            module: {(None, text): [("a.py", 1)] for text in texts} for module, texts in found.items()
        })
        monkeypatch.setattr(extract, "po_path", lambda module, language: paths[module])
        monkeypatch.setattr(extract, "existing_catalogs", lambda language: [p for p in paths.values() if p.is_file()])
        extract.update("en")
        return {module: extract.read_catalog(path, "en") for module, path in paths.items()}

    def test_a_slightly_changed_text_keeps_its_translation_to_review(self, tmp_path, monkeypatch):
        catalogs = self._update(tmp_path, monkeypatch, found={"core": ["Droit refusé sur la table des cours."]},
                                existing={"core": [("Droit refusé sur la table des cours", "Permission denied on the lessons table", ())]})
        message = catalogs["core"]["Droit refusé sur la table des cours."]
        assert message.string == "Permission denied on the lessons table"
        assert message.fuzzy  # « à relire » : pas utilisée tant qu'un traducteur ne l'a pas validée
        assert catalogs["core"].get("Droit refusé sur la table des cours") is None  # l'ancien texte disparaît

    def test_a_text_moving_to_another_catalog_keeps_its_translation(self, tmp_path, monkeypatch):
        catalogs = self._update(tmp_path, monkeypatch, found={"core": ["Enregistrer"], "module": []},
                                existing={"module": [("Enregistrer", "Save", ())]})
        assert catalogs["core"]["Enregistrer"].string == "Save"
        assert not catalogs["core"]["Enregistrer"].fuzzy


class TestExtraction:
    """Relevé par Babel et nos extracteurs (backend/app/core/i18n/extract.py, extractors.py)."""

    @pytest.fixture(scope="class")
    def found(self):
        from backend.app.core.i18n import extract

        return extract.collect()

    def test_every_kind_of_source_is_read(self, found):
        def has(module, text):
            return any(message == text for (_context, message) in found[module])

        assert has("timetable_base", "Emploi du temps")  # __manifest__.py (libellé)
        assert has("timetable_base", "Aucun cours à afficher.")  # gabarit de rapport (Jinja)
        assert has("base_school", "Établissement")  # ui.json (menu)
        assert has("__core__", "Identifiant ou mot de passe incorrect.")  # _() dans le code Python

    def test_texts_go_to_the_catalog_of_their_module_and_shared_ones_to_the_core(self, found):
        from backend.app.core.i18n.extract import CORE

        core = set(found[CORE])
        for module, messages in found.items():
            if module != CORE:
                assert not core & set(messages), module

    def test_catalogs_are_up_to_date(self, found):
        """Chaque texte relevé figure dans le `.po` de son module. En cas d'échec :
        `python -m backend.app.core.i18n extract`, puis traduire les nouveaux textes."""
        from backend.app.core.i18n.extract import po_path, read_catalog

        missing = []
        for module, messages in found.items():
            if not messages:
                continue
            catalog = read_catalog(po_path(module, "en"), "en")
            missing += [f"{module} : {message!r}" for (context, message) in messages
                        if catalog.get(message, context) is None]
        assert not missing, "\n".join(missing)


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
        assert client.get("/boum", headers={"Accept-Language": "en-GB,en"}).json()["message"] == "Save"
        assert client.get("/boum", headers={"Accept-Language": "fr-FR"}).json()["message"] == "Enregistrer"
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
        from backend.app.core.api.ui_endpoints import PreferencesPayload, set_preferences

        french = User.create(db, {"first_name": "Anne", "last_name": "Martin", "email": None})
        english = User.create(db, {"first_name": "John", "last_name": "Smith", "email": None})
        # L'utilisateur choisit sa langue lui-même, sans droit d'écriture sur `users`.
        db.skolastix_user_id = english.id
        assert set_preferences(PreferencesPayload(language="en"), db, english) == {"language": "en", "languages": i18n.LANGUAGES}
        db.skolastix_user_id = None
        db.refresh(english)
        return french, english

    def test_unknown_language_is_refused(self, db_session):
        from fastapi import HTTPException

        from backend.app.core.api.ui_endpoints import PreferencesPayload, set_preferences

        user = User.create(db_session, {"first_name": "A", "last_name": "B", "email": None})
        with pytest.raises(HTTPException) as refused:
            set_preferences(PreferencesPayload(language="xx"), db_session, user)
        assert refused.value.status_code == 400

    def test_language_is_private_to_the_generic_api(self):
        from backend.app.core.api.generic import sqla_to_dict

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
        from backend.app.core.reports import get_report
        from backend.app.core.reports.base import render_html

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
    def test_language_route_is_public_and_follows_the_browser(self):
        """Avant la connexion, l'interface ne demande au serveur que la langue : ses textes sont
        compilés avec elle (catalogues séparés, specs/archive/plan_traductions.md)."""
        from backend.app.main import app

        client = TestClient(app)
        english = client.get("/api/ui/language", headers={"Accept-Language": "en-US"}).json()
        assert english == {"language": "en", "languages": {"fr": "Français", "en": "English"}, "demo_instance": False}
        assert client.get("/api/ui/language", headers={"Accept-Language": "fr-FR"}).json()["language"] == "fr"
        assert client.get("/api/ui/language", headers={"Accept-Language": "de"}).json()["language"] == "fr"  # instance
        assert client.get("/api/ui/translations").status_code in (404, 405)  # plus de textes servis

    def test_new_routes_stay_out_of_the_published_schema(self):
        from backend.app.main import app

        paths = app.openapi()["paths"]
        assert not any(path.startswith(("/api/ui/language", "/api/ui/preferences", "/api/ui/schema")) for path in paths)
