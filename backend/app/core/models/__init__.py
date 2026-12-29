from backend.app.core.models.base import Base
from backend.app.core.models.user import User, UserIdentityProvider
from backend.app.core.models.password_reset_token import PasswordResetToken
from backend.app.core.models.access import ResGroup, IrModelAccess
from backend.app.core.models.custom_filter import CustomFilter
from backend.app.core.models.system_setting import SystemSetting
from backend.app.core.models.export_template import ExportTemplate
from backend.app.core.models.data_import_mapping import DataImportMapping
# Paramètre système de l'import générique (plafond de lignes), déclaré avant la publication du schéma.
import backend.app.core.data_exchange.settings  # noqa: E402,F401
# Nom de la base (paramètre système) et résumé d'une base pour le sélecteur, que les modules complètent.
import backend.app.core.database_summary  # noqa: E402,F401
# Assistant d'import générique (TransientModel du socle, architecture.md § 29.J).
import backend.app.core.data_exchange.wizard  # noqa: E402,F401

# Table de verrou "mode exclusif" (voir core/exclusive_mode.py) : PAS un modèle ORM (donc jamais
# exposé via /api/generic), mais son import doit tout de même se produire tôt et systématiquement
# pour que le listener before_flush qu'il enregistre soit actif dans tout contexte qui importe ce
# paquet (API, solveur, tests) — exactement pour la même raison que tous les modèles ci-dessus.
import backend.app.core.exclusive_mode  # noqa: E402,F401

# Table push_subscriptions (appareils abonnés aux notifications, voir core/notifications) : PAS un
# modèle ORM non plus, jamais exposée par l'API générique — importée tôt pour que create_all() et la
# mise à niveau des bases la créent.
import backend.app.core.notifications  # noqa: E402,F401

# Table ir_modules (modules réellement présents dans une base, voir core/modules/state.py) : PAS un
# modèle ORM, même raisonnement que ci-dessus — importée tôt pour que create_all() la crée.
import backend.app.core.modules.state  # noqa: E402,F401

# Modules de l'instance (voir core/modules/, architecture.md § 28) : chargés ICI, dès que les
# modèles du socle sont importés, pour que tout code qui importe les modèles — API, solveur,
# scripts, tests — voie les mêmes classes, extensions comprises. Idempotent.
from backend.app.core.modules import load_modules  # noqa: E402

load_modules()


def __getattr__(name):
    """
    Compatibilité : une classe de modèle déplacée dans un module (voir architecture.md § 28) reste
    importable depuis ce paquet — `from backend.app.core.models import RefWeightingCoefficient` —
    pourvu que son module soit chargé par l'instance. Rien n'est importé d'avance : la recherche
    se fait parmi les classes déjà enregistrées.
    """
    from backend.app.core.models.base import Base

    for mapper in Base.registry.mappers:
        if mapper.class_.__name__ == name:
            return mapper.class_
    raise AttributeError(f"module 'backend.app.core.models' has no attribute {name!r}")
