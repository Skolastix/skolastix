"""
Non-régression XSS du rapport de l'affectation des enseignants — test déplacé de
backend/tests/test_wizard_html_escaping.py avec l'assistant, vérifications inchangées.
"""


class TestWizardReportsEscapeTheirData:
    def test_teacher_assignment_warnings_are_escaped(self):
        from backend.app.modules.timetable_preparation.wizards.teacher_assignment import _render_warnings_html

        html = _render_warnings_html([{"message": '<img src=x onerror="alert(1)">'}])

        assert "<img" not in html
        assert "&lt;img" in html
