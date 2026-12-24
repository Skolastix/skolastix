"""Limites de poids pédagogique et mode d'évaluation de la demi-pension de l'établissement (module timetable_base), ajoutés à `School` du module base_school."""
from sqlalchemy import Float, String
from sqlalchemy.orm import mapped_column

from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.school import School
from backend.app.core.i18n import N_


class SchoolTimetable(ModelExtension):
    __extends__ = School

    # Limites de poids pédagogique (matières lourdes)
    max_pedagogic_weight_per_day = mapped_column(Float, nullable=True, info={"after": "phone", "label": N_("Poids pédagogique max par jour"), "min": "0.0", "step": "0.5"})
    max_pedagogic_weight_per_morning = mapped_column(Float, nullable=True, info={"after": "max_pedagogic_weight_per_day", "label": N_("Poids pédagogique max par matinée"), "min": "0.0", "step": "0.5"})
    max_pedagogic_weight_per_afternoon = mapped_column(Float, nullable=True, info={"after": "max_pedagogic_weight_per_morning", "label": N_("Poids pédagogique max par après-midi"), "min": "0.0", "step": "0.5"})

    # Demi-pension (spec.md BR-006, « Choix du mode ») : comment les classes de cet établissement
    # sont évaluées — « Automatique » (par élèves dès qu'aucun élève n'est sans classe), ou forcé.
    # Un réglage visible, jamais modifié par un assistant ; édité dans Paramètres > Demi-pension.
    half_board_evaluation_mode = mapped_column(String(10), nullable=False, default="auto", server_default="auto", info={
        "after": "max_pedagogic_weight_per_afternoon",
        "label": N_("Demi-pension : évaluation des classes"),
        "type": "select",
        "options": [
            {"value": "auto", "label": N_("Automatique")},
            {"value": "division", "label": N_("Par classe")},
            {"value": "students", "label": N_("Par élèves")},
        ],
        "help": N_("Automatique : par élèves quand plus aucun élève n'est sans classe, par classe sinon."),
    })
