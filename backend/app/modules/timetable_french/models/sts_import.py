"""
Import STS-web (module base_school_french) : l'horaire hebdomadaire d'un PROGRAMME, quand le flux en
porte un, alimente le gabarit MefService — volume total en classe entière, arrondi au pas horaire de
la grille (voir base_school_french/wizards/sts_import.py::_programme_vals).
"""
from typing import TYPE_CHECKING

from backend.app.core.models.system_setting import SystemSetting
from backend.app.core.modules import ModelExtension
from backend.app.modules.base_school_french.wizards.sts_import import WizardStsImport

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _WizardStsImportExtension = WizardStsImport
else:
    _WizardStsImportExtension = ModelExtension


class WizardStsImportWeeklyHours(_WizardStsImportExtension):
    __extends__ = WizardStsImport

    @classmethod
    def _programme_entry(cls, db, programme, **kwargs) -> dict:
        # L'horaire va entièrement en `weekly_duration_full_class_minutes` : le programme donne un
        # volume total, jamais sa répartition entre classe entière, effectif réduit et dédoublé —
        # c'est au planificateur de la ventiler en pré-rentrée. Il est arrondi au pas horaire de la
        # grille, faute de quoi la contrainte de multiple du modèle le refuserait.
        entree = super()._programme_entry(db, programme, **kwargs)
        pas_texte = SystemSetting.get_system_setting_value(db, "STANDARD_TIMESLOT_DURATION")
        assert pas_texte is not None  # paramètre obligatoire, qu'on ne peut pas supprimer (timetable_base)
        pas = int(pas_texte)
        try:
            minutes = round(float(programme["horaire"] or 0) * 60 / pas) * pas
        except (TypeError, ValueError):
            minutes = 0
        if minutes:
            return {"weekly_duration_full_class_minutes": minutes, **entree}
        return entree
