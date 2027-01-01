"""
Texte mis en forme (core/richtext.py, specs/archive/proposition_texte_mis_en_forme.md) : nettoyage à chaque
écriture par le type de colonne RichText, texte brut hors de la fiche (export, assistant), recherche
« contient » avec le terme échappé, conversion des colonnes existantes, schéma publié.
"""
from types import SimpleNamespace

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, select

from backend.app.core.access_control import _compile_path
from backend.app.core.api.generic import make_pydantic_model
from backend.app.core.data_exchange.export import _leaf_values
from backend.app.core.data_exchange.fields import resolve_path
from backend.app.core.richtext import (
    RichText,
    escape_search_term,
    html_to_text,
    migrate_column_to_richtext,
    sanitize_richtext,
)
from backend.app.modules.base_school.models.student import StudentAccompanimentProject
from backend.app.modules.timetable_base.models.course import Course
from backend.app.modules.timetable_base.models.student_course_adjustment import StudentCourseAdjustment


class TestSanitize:
    def test_plain_text_becomes_paragraphs_with_line_breaks(self):
        assert sanitize_richtext("PPS validé.\nSortie d'anglais\n\nÀ revoir : a < b & c") == \
            "<p>PPS validé.<br>Sortie d'anglais</p><p>À revoir : a &lt; b &amp; c</p>"

    def test_only_the_format_set_is_kept(self):
        dirty = ('<h1>Titre</h1><p style="color:red" onclick="x()">Un <strong>gras</strong>, <em>italique</em>, '
                 '<u>souligné</u>, <span style="font-size:30px">grand</span></p><img src=x onerror="alert(1)">'
                 '<script>alert(1)</script><ul><li><p>a</p></li></ul><ol><li>b</li></ol>')
        assert sanitize_richtext(dirty) == ('Titre<p>Un <strong>gras</strong>, <em>italique</em>, <u>souligné</u>, grand</p>'
                                            '<ul><li><p>a</p></li></ul><ol><li>b</li></ol>')

    def test_links_keep_only_safe_addresses_and_open_in_a_new_tab(self):
        cleaned = sanitize_richtext('<p><a href="https://ent.fr/x">ok</a> <a href="javascript:alert(1)">mal</a> '
                                    '<a href="mailto:a@b.fr">courriel</a> <a href="data:text/html,x">data</a></p>')
        assert '<a href="https://ent.fr/x" target="_blank" rel="noopener noreferrer nofollow">ok</a>' in cleaned
        assert "javascript" not in cleaned and "data:" not in cleaned
        assert 'href="mailto:a@b.fr"' in cleaned

    def test_legacy_bold_and_italic_are_kept_as_strong_and_em(self):
        assert sanitize_richtext('<p><b>gras</b> et <I class="x">ita</I></p>') == "<p><strong>gras</strong> et <em>ita</em></p>"

    @pytest.mark.parametrize("value", [None, "", "   ", "<p></p>", "<p><br></p>", "<p></p><p></p>"])
    def test_empty_values_become_null(self, value):
        assert sanitize_richtext(value) is None

    def test_empty_edge_paragraphs_are_removed(self):
        assert sanitize_richtext("<p></p><p>a</p><p></p><p><br></p>") == "<p>a</p>"

    def test_sanitizing_twice_changes_nothing(self):
        once = sanitize_richtext("<p><strong>a</strong></p><ul><li><p>b</p></li></ul><p><a href='https://x.fr'>l</a></p>")
        assert sanitize_richtext(once) == once


class TestPlainText:
    def test_lists_links_and_paragraphs(self):
        value = ('<p><strong>PPS</strong> validé</p><ul><li><p>un</p></li><li><p>deux</p></li></ul>'
                 '<ol><li><p>A</p></li><li><p>B</p></li></ol><p>Pièce : <a href="https://ent.fr/x">notif</a></p>')
        assert html_to_text(value) == "PPS validé\n- un\n- deux\n1. A\n2. B\nPièce : notif (https://ent.fr/x)"

    def test_text_without_tags_is_returned_as_is(self):
        assert html_to_text("a < b\nc") == "a < b\nc"
        assert html_to_text(None) == ""


class TestColumnType:
    @pytest.fixture
    def table(self):
        engine = create_engine("sqlite://")
        metadata = MetaData()
        table = Table("notes_demo", metadata, Column("id", Integer, primary_key=True), Column("body", RichText))
        metadata.create_all(engine)
        return engine, table

    def test_every_write_is_sanitized(self, table):
        engine, notes = table
        with engine.begin() as c:
            c.execute(notes.insert(), [{"id": 1, "body": "texte\nsimple"}, {"id": 2, "body": "<p onclick='x'>a <script>b</script></p>"}])
            c.execute(notes.update().where(notes.c.id == 1).values(body="<p></p>"))
        with engine.begin() as c:
            assert dict(c.execute(select(notes.c.id, notes.c.body)).all()) == {1: None, 2: "<p>a </p>"}

    def test_search_terms_are_never_sanitized(self, table):
        engine, notes = table
        with engine.begin() as c:
            c.execute(notes.insert(), [{"id": 1, "body": "A & B"}])
            term = f"%{escape_search_term('A & B')}%"
            assert c.execute(select(notes.c.id).where(notes.c.body.ilike(term))).scalars().all() == [1]

    def test_domain_search_escapes_the_term(self):
        clause = _compile_path(Course, ["memo"], "ilike", "A & B")
        assert clause.right.value == "%A &amp; B%"
        # Une colonne de texte ordinaire garde le terme tel quel.
        assert _compile_path(Course, ["name"], "ilike", "A & B").right.value == "%A & B%"

    def test_existing_column_is_converted(self, tmp_path):
        from sqlalchemy import text
        engine = create_engine(f"sqlite:///{tmp_path / 'conv.db'}")
        with engine.begin() as c:
            c.execute(text('CREATE TABLE "demo_conv" (id INTEGER PRIMARY KEY, notes VARCHAR(255))'))
            c.execute(text("INSERT INTO demo_conv (id, notes) VALUES (1, 'ligne 1\nligne 2'), (2, NULL), (3, '<p>déjà</p>')"))
        with engine.begin() as c:
            assert migrate_column_to_richtext(c, "demo_conv", "notes") == 1
            assert migrate_column_to_richtext(c, "demo_conv", "notes") == 0
            rows = dict(c.execute(text("SELECT id, notes FROM demo_conv")).all())
        assert rows == {1: "<p>ligne 1<br>ligne 2</p>", 2: None, 3: "<p>déjà</p>"}


class TestPublishedAndExported:
    @pytest.mark.parametrize("model, key", [(StudentCourseAdjustment, "comment"), (Course, "memo"), (StudentAccompanimentProject, "notes")])
    def test_first_wave_fields_are_published_richtext(self, model, key):
        prop = make_pydantic_model(model, include_id=True).model_json_schema()["properties"][key]
        assert prop["ui_type"] == "richtext"

    def test_export_gives_plain_text_unless_import_compatible(self):
        field_path = resolve_path(Course, "memo")
        records = [SimpleNamespace(memo="<p><strong>Salle</strong> 12</p><ul><li><p>vidéo</p></li></ul>"), SimpleNamespace(memo=None)]
        assert _leaf_values(None, records, field_path, None, import_compatible=False) == ["Salle 12\n- vidéo", None]
        assert _leaf_values(None, records, field_path, None, import_compatible=True)[0].startswith("<p><strong>Salle")
