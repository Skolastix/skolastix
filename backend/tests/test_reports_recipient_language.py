"""
Langue du destinataire dans les rapports (lot 11 — specs/archive/plan_modularite.md § 5.8, architecture.md § 28.O).

Un même PDF peut contenir une page en français pour M. X et une page en anglais pour Mme Y, sans
choix à faire au moment d'imprimer : chaque personne porte une « Langue pour les documents », et le
rapport déclare où la trouver (`ReportDef.language_field`). Sans langue, ou pour un rapport qui n'en
déclare pas, c'est celle de l'utilisateur qui imprime ; et rien ne change alors dans le document.
"""
import re

import pytest
from sqlalchemy.orm import sessionmaker

from backend.app.core.i18n import use_language
from backend.app.core.models.base import Base
from backend.app.core.modules import ModuleError
from backend.app.core.reports import get_report
from backend.app.core.reports.base import ReportDef, recipient_language, render_html
from backend.tests.db_test_utils import make_test_engine

pytestmark = pytest.mark.requires_modules("base_school_french")

test_engine = make_test_engine()
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    from backend.app.core.models import SystemSetting
    from backend.app.modules.timetable_base.models.grid_day_settings import GridDaySettings

    Base.metadata.create_all(bind=test_engine)
    db = TestSessionLocal()
    try:
        # Grille : lundi et mardi, 8h-9h (même amorçage que test_reports_timetable.py).
        SystemSetting.create(db, {"key": "STANDARD_TIMESLOT_DURATION", "value": "30"})
        for day_of_week in range(1, 8):
            db.execute(Base.metadata.tables["grid_day_settings"].insert().values(day_of_week=day_of_week))
        db.commit()
        for day_of_week in (1, 2):
            db.query(GridDaySettings).filter(GridDaySettings.day_of_week == day_of_week).first().update(db, {
                "hour_day_start_minutes_after_midnight": 480, "hour_day_end_minutes_after_midnight": 540,
            })
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


def _teacher(db, code: str, last_name: str, language=None):
    from backend.app.modules.base_school.models.school import School
    from backend.app.modules.base_school.models.teacher import Teacher

    school = db.query(School).first() or School.create(db, {"name": "Collège", "uai": "1234567A"})
    return Teacher.create(db, {
        "code": code, "first_name": "Prénom", "last_name": last_name, "school_id": school.id,
        "document_language": language,
    })


def _pages(html: str) -> list[str]:
    return html.split('<div class="timetable-page')[1:]


class TestRecipientLanguage:
    def test_each_page_follows_its_recipient(self, db_session):
        french = _teacher(db_session, "T1", "Martin")
        english = _teacher(db_session, "T2", "Smith", "en")
        with use_language("fr"):
            html = render_html(get_report("timetable_teacher"), db_session, [french.id, english.id], {})
        first, second = _pages(html)
        assert "Emploi du temps — Professeur" in first and "Lundi" in first
        assert "Timetable — Teacher" in second and "Monday" in second and "Lundi" not in second
        # Texte écrit dans le gabarit lui-même (et non calculé en Python) : il suit aussi la page.
        assert 'timetable-hour-header">Horaire<' in first and 'timetable-hour-header">Time<' in second
        # « Édité le… Page » suit chaque page : un libellé par page, dans sa langue.
        assert "string(printed-label, first)" in html
        assert 'data-label="Édité le' in first and 'data-label="Printed on' in second

    def test_a_single_language_document_is_unchanged(self, db_session):
        teacher = _teacher(db_session, "T1", "Martin")
        with use_language("fr"):
            html = render_html(get_report("timetable_teacher"), db_session, [teacher.id], {})
        assert "printed-label" not in html and "page-printed-marker" not in html
        assert '@top-right { content: "Édité le' in html

    def test_an_english_recipient_printed_alone_gets_an_english_header(self, db_session):
        teacher = _teacher(db_session, "T1", "Smith", "en")
        with use_language("fr"):
            html = render_html(get_report("timetable_teacher"), db_session, [teacher.id], {})
        assert "Timetable — Teacher" in html and 'data-label="Printed on' in html

    def test_reports_without_language_field_stay_in_the_printer_language(self, db_session):
        from backend.app.modules.timetable_base.models.classroom import Classroom

        teacher = _teacher(db_session, "T1", "Smith", "en")
        room = Classroom.create(db_session, {"code": "S1", "name": "Salle 1", "school_id": teacher.school_id})
        with use_language("fr"):
            html = render_html(get_report("timetable_classroom"), db_session, [room.id], {})
        assert "Emploi du temps — Salle" in html and "printed-label" not in html

    def test_the_rest_of_the_request_keeps_the_printer_language(self, db_session):
        from backend.app.core.i18n import get_language

        teacher = _teacher(db_session, "T1", "Smith", "en")
        with use_language("fr"):
            render_html(get_report("timetable_teacher"), db_session, [teacher.id], {})
            assert get_language() == "fr"

    def test_unknown_language_values_are_refused(self, db_session):
        with pytest.raises(ValueError):
            _teacher(db_session, "T1", "Smith", "xx")


class TestLanguageField:
    def test_path_is_followed_and_normalized(self):
        class Person:
            document_language = "en-GB"

        class Link:
            person = Person()

        assert recipient_language("document_language", Person()) == "en"
        assert recipient_language("person.document_language", Link()) == "en"
        assert recipient_language(None, Person()) is None
        assert recipient_language("person.document_language", type("Empty", (), {"person": None})()) is None

    def test_paths_are_checked(self):
        from backend.app.core.reports import _check_language_field
        from backend.app.modules.base_school.models.teacher import Teacher

        def report(field):
            return ReportDef(name="x", label="x", model=Teacher, template="x", get_values=None, filename=None, language_field=field)

        _check_language_field(report("document_language"))
        with pytest.raises(ModuleError, match="inconnu"):
            _check_language_field(report("documnet_language"))
        with pytest.raises(ModuleError, match="liste"):
            _check_language_field(report("subjects.code"))
        with pytest.raises(ModuleError, match="colonne"):
            _check_language_field(report("school"))
