"""Compteur des envois SIECLE (export élèves/groupes) : paramètre système du module base_school_french."""
from typing import TYPE_CHECKING

from backend.app.core.i18n import N_
from backend.app.core.models.system_setting import SystemSetting, declare_setting
from backend.app.core.modules import ModelExtension

# Compteur géré par wizard_eleves_export.rpc_export (voir SystemSetting.increment_siecle_group_export_seq) :
# jamais éditable à la main.
SIECLE_GROUP_EXPORT_SEQ = declare_setting(
    "SIECLE_GROUP_EXPORT_SEQ", N_("Dernier envoi SIECLE des élèves et groupes"),
    read_only=True, after=["SCHOOL_YEAR"], section="import_export",
    help=N_("Numéro du dernier envoi (NUM_ENVOI), augmenté à chaque export vers SIECLE."),
)


# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    # Vu avec ce qu'y ajoute base_school, dont ce module dépend (get_school_year…).
    from backend.app.modules.base_school.models.settings import SystemSettingSchool

    _SystemSettingExtension = SystemSettingSchool
else:
    _SystemSettingExtension = ModelExtension


class SystemSettingSiecle(_SystemSettingExtension):
    __extends__ = SystemSetting

    @classmethod
    def get_siecle_group_export_seq(cls, db) -> int:
        """Valeur ACTUELLE du compteur NUM_ENVOI (dernier envoi effectué), 0 si aucun export
        élèves/groupes vers SIECLE n'a encore été généré."""
        setting = db.query(cls).filter(cls.key == SIECLE_GROUP_EXPORT_SEQ).first()
        return int(setting.value) if setting and setting.value and setting.value.isdigit() else 0

    @classmethod
    def increment_siecle_group_export_seq(cls, db) -> int:
        """
        Incrémente et persiste le compteur, renvoie le NUM_ENVOI à écrire dans le fichier qui
        vient d'être généré. Appelé une seule fois, au moment de l'écriture réelle du fichier
        (wizard_eleves_export.rpc_export) — jamais à la prévisualisation, sous peine de brûler des
        numéros pour des exports jamais réellement transmis.
        """
        suivant = cls.get_siecle_group_export_seq(db) + 1
        setting = db.query(cls).filter(cls.key == SIECLE_GROUP_EXPORT_SEQ).first()
        if setting:
            setting.update(db, {"value": str(suivant)})
        else:
            cls.create(db, {"key": SIECLE_GROUP_EXPORT_SEQ, "value": str(suivant)})
        return suivant

