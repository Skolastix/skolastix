"""
Dotation horaire globale de l'établissement (DHG), ajoutée à `School` de base_school par la
préparation de la rentrée (spec.md, « TRMD et dotation » ; proposition_pre_rentree.md, P5,
décisions 9 et 10) : les trois valeurs notifiées à l'établissement, en minutes comme les autres
durées. Annuelles et propres à un établissement ; elles se saisissent dans la fiche de dotation de
l'écran « TRMD et dotation » (modèle transitoire `TrmdDotation`), qui les écrit ici.
"""
from typing import TYPE_CHECKING

from sqlalchemy import Integer
from sqlalchemy.orm import mapped_column

from backend.app.core.i18n import N_
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school.models.school import School

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SchoolExtension = School
else:
    _SchoolExtension = ModelExtension


class SchoolPreparation(_SchoolExtension):
    __extends__ = School

    dhg_total_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={
        "after": "max_pedagogic_weight_per_afternoon", "label": N_("Dotation horaire globale"), "type": "duration", "min": 0,
        "help": N_("Heures globales notifiées à l'établissement (heures postes et HSA)."),
    })
    dhg_hsa_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={
        "after": "dhg_total_minutes", "label": N_("dont HSA"), "type": "duration", "min": 0,
    })
    dhg_imp_minutes = mapped_column(Integer, nullable=False, default=0, server_default="0", info={
        "after": "dhg_hsa_minutes", "label": N_("IMP"), "type": "duration", "min": 0,
        "help": N_("Indemnités pour missions particulières, comptées en heures comme la colonne IMP du TRMD."),
    })
