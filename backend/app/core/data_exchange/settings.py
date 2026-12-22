"""
Paramètres système de l'import et de l'export génériques (voir architecture.md § 29, § 28.I).
Importé avec les modèles du socle (core/models/__init__.py), pour que la clé soit déclarée avant la
publication du schéma.
"""
from backend.app.core.i18n import N_
from backend.app.core.models.system_setting import declare_setting

# Au-delà, un fichier est refusé avant toute lecture des lignes : un import est une transaction
# unique (tout ou rien), et un fichier démesuré la tiendrait ouverte trop longtemps.
DEFAULT_MAX_IMPORT_ROWS = 10000
DATA_IMPORT_MAX_ROWS = declare_setting(
    "DATA_IMPORT_MAX_ROWS",
    N_("[Import] : nombre maximal de lignes par fichier (vide : 10 000)"),
)
