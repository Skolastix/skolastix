"""
Paramètres système de l'import et de l'export génériques (voir architecture.md § 29, § 28.I).
Importé avec les modèles du socle (core/models/__init__.py), pour que la clé soit déclarée avant la
publication du schéma.
"""
from backend.app.core.i18n import N_
from backend.app.core.models.system_setting import declare_setting, declare_setting_section

# Au-delà, un fichier est refusé avant toute lecture des lignes : un import est une transaction
# unique (tout ou rien), et un fichier démesuré la tiendrait ouverte trop longtemps.
DEFAULT_MAX_IMPORT_ROWS = 10000
# Rubriques de la page de réglages déclarées par le socle (voir system_setting.py).
SETTINGS_SECTION_IMPORT_EXPORT = declare_setting_section("import_export", N_("Import et export"), sequence=80)
DATA_IMPORT_MAX_ROWS = declare_setting(
    "DATA_IMPORT_MAX_ROWS",
    N_("Lignes par fichier importé"),
    section=SETTINGS_SECTION_IMPORT_EXPORT, value_type="number", min=1, unit=N_("lignes"),
    placeholder="10 000", help=N_("Nombre maximal de lignes d'un fichier importé. Vide : 10 000."),
)
