"""
Non-régression XSS sur les champs `type: "html"` des assistants (voir core/html_text.py).

Ces champs sont rendus par `innerHTML` côté frontend (components/widgets/fields/HtmlField.vue) : le HTML produit
par un assistant s'EXÉCUTE dans le navigateur de qui le lance. Comme les libellés interpolés
viennent de la base — et, pour l'import STS-web, du fichier XML fourni par l'utilisateur — un nom
d'enseignant valant `<img src=x onerror=…>` suffisait à exécuter du JavaScript dans la session d'un
administrateur.

Le test vérifie la PROPRIÉTÉ (aucune balise hostile ne ressort intacte), pas la présence d'un appel
à `esc()` : c'est ce qui doit rester vrai quelle que soit la façon dont ces rapports seront
reconstruits plus tard.
"""
import pytest

from backend.app.core.html_text import esc

# Charges utiles classiques : une balise qui s'exécute sans interaction, une sortie d'attribut, et
# une fermeture de balise prématurée.
PAYLOADS = [
    '<img src=x onerror="alert(1)">',
    '"><script>alert(1)</script>',
    "'; alert(1); //",
]


class TestEscHelper:
    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_no_active_markup_survives(self, payload):
        rendered = esc(payload)
        assert "<" not in rendered
        assert ">" not in rendered
        assert '"' not in rendered
        assert "'" not in rendered

    def test_none_becomes_an_empty_string_not_the_word_none(self):
        assert esc(None) == ""

    def test_plain_text_is_left_readable(self):
        assert esc("Collège Jean Jaurès") == "Collège Jean Jaurès"


class TestWizardReportsEscapeTheirData:
    """Bout en bout sur les constructeurs de rapports qui interpolent des données."""

    # test_skipped_report_… et test_missing_report_… (rapports de l'import STS-web) : déplacés avec
    # l'import dans le module base_school_french (tests/test_sts_import_html_escaping.py).

    # test_teacher_assignment_warnings_are_escaped : déplacé avec l'assistant dans le module
    # timetable_preparation (tests/test_teacher_assignment_html_escaping.py).


class TestSharedWarningsAndCallouts:
    """`warnings_html` et `callout_html` (audit SEP-6, points 2 et 3) : une seule fonction pour tous
    les assistants, classes sémantiques au lieu de couleurs, pluriel traduit."""

    @pytest.mark.parametrize("payload", PAYLOADS)
    def test_warnings_are_escaped(self, payload):
        from backend.app.core.html_text import warnings_html

        html = warnings_html([payload])
        assert "<script" not in html and "<img" not in html
        assert esc(payload) in html

    def test_no_warning_is_said_plainly(self):
        from backend.app.core.html_text import warnings_html

        assert warnings_html([]) == "<p>Aucun avertissement.</p>"

    def test_warnings_use_the_semantic_warning_callout_without_any_color(self):
        from backend.app.core.html_text import warnings_html

        html = warnings_html(["Premier.", "Second."])
        assert html.startswith('<div class="sk-callout is-warning">')
        assert "2 avertissement(s) :" in html
        assert html.count("<li>") == 2
        assert "style=" not in html and "#" not in html

    def test_title_is_a_translated_plural(self):
        from backend.app.core.html_text import warnings_html
        from backend.app.core.i18n import reset_catalogs, use_language

        reset_catalogs()
        with use_language("en"):
            assert "1 warning:" in warnings_html(["x"])
            assert "2 warnings:" in warnings_html(["x", "y"])
            assert warnings_html([]) == "<p>No warnings.</p>"

    @pytest.mark.parametrize("kind", ["info", "warning", "danger", "success"])
    def test_callout_wraps_its_body_in_a_semantic_class(self, kind):
        from backend.app.core.html_text import callout_html

        assert callout_html(kind, "<p>x</p>") == f'<div class="sk-callout is-{kind}"><p>x</p></div>'

    def test_callout_refuses_an_unknown_kind(self):
        from backend.app.core.html_text import callout_html

        with pytest.raises(ValueError):
            callout_html("blue", "<p>x</p>")


class TestNoHardcodedColorInWizardHtml:
    """Plus aucun style en ligne dans le HTML des assistants : le serveur dit ce que c'est, le front
    décide de l'apparence (classes `sk-callout`, `sk-danger-text` du widget `html` de la fiche,
    frontend/src/components/widgets/fields/HtmlField.vue)."""

    def test_python_sources_write_no_inline_style(self):
        import re
        from pathlib import Path

        app = Path(__file__).resolve().parents[1] / "app"
        offenders = []
        for path in app.rglob("*.py"):
            if "/tests/" in path.as_posix():
                continue
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if re.search(r"""<[a-z]+[^>]*\sstyle=\\?["']""", line) or "wizard-danger-text" in line:
                    offenders.append(f"{path.relative_to(app)}:{number}")
        assert not offenders, offenders

    def test_semantic_classes_are_styled_once_by_the_frontend(self):
        from pathlib import Path

        vue = (Path(__file__).resolve().parents[2] / "frontend/src/components/widgets/fields/HtmlField.vue").read_text(encoding="utf-8")
        for selector in (".sk-callout.is-info", ".sk-callout.is-warning", ".sk-callout.is-danger",
                         ".sk-callout.is-success", ".sk-danger-text"):
            assert vue.count(f".form-html-content :deep({selector}) {{") == 1, selector
