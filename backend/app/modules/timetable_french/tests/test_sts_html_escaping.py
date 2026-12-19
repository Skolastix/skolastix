"""
Non-régression XSS du rapport d'audit STS-web (champ `type: "html"` de l'assistant d'export), déplacé
de backend/tests/test_wizard_html_escaping.py avec le module timetable_french — mêmes vérifications.
"""


class TestStsAuditReportEscapesItsData:
    def test_audit_report_escapes_the_school_name(self):
        from backend.app.modules.timetable_french.wizards.sts_export import _audit_html

        class _School:
            name = '<img src=x onerror="alert(1)">'

        html = _audit_html([], _School())

        assert "<img" not in html
