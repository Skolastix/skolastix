"""
Non-régression XSS des rapports de l'import STS-web — tests déplacés de
backend/tests/test_wizard_html_escaping.py avec l'import, vérifications inchangées.
"""


class TestWizardReportsEscapeTheirData:
    def test_skipped_report_escapes_labels_codes_and_reasons(self):
        from backend.app.modules.base_school_french.wizards.sts_import import _skipped_html, ENTITY_LABELS

        plan = {key: {"create": [], "update": [], "skipped": []} for key, _ in ENTITY_LABELS}
        first_key = ENTITY_LABELS[0][0]
        plan[first_key]["skipped"] = [{
            "label": '<img src=x onerror="alert(1)">',
            "code": "<script>alert(2)</script>",
            "reason": "<b>gras</b>",
        }]

        html = _skipped_html(plan)

        assert "<img" not in html
        assert "<script>" not in html
        assert "<b>" not in html
        assert "&lt;img" in html  # la valeur reste VISIBLE, simplement inerte

    def test_missing_report_escapes_labels_and_codes(self):
        from backend.app.modules.base_school_french.wizards.sts_import import _missing_html, ENTITY_LABELS

        missing = {key: [] for key, _ in ENTITY_LABELS}
        missing[ENTITY_LABELS[0][0]] = [{"label": "<script>alert(1)</script>", "code": "<x>"}]

        html = _missing_html(missing)

        assert "<script>" not in html
        assert "<x>" not in html
