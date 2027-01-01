"""
Non-régression XSS du rapport de l'affectation des enseignants — test déplacé de
backend/tests/test_wizard_html_escaping.py avec l'assistant. Depuis l'audit SEP-6, l'assistant
passe par la fonction commune `core/html_text.py::warnings_html` (testée aussi dans
test_wizard_html_escaping.py) : on vérifie ici qu'il lui transmet bien les messages, échappés.
"""
from unittest.mock import patch


class TestWizardReportsEscapeTheirData:
    def test_teacher_assignment_warnings_are_escaped(self):
        from backend.app.modules.timetable_preparation.wizards import teacher_assignment

        result = {"proposals": [], "warnings": [{"message": '<img src=x onerror="alert(1)">'}]}
        wizard = teacher_assignment.WizardTeacherAssignment(id=1, info_html="")
        with patch.object(teacher_assignment, "compute_assignment_proposal", return_value=result):
            html = wizard.rpc_simulate(None)["warnings_html"]

        assert "<img" not in html
        assert "&lt;img" in html
        assert 'class="sk-callout is-warning"' in html
