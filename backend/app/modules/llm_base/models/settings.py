"""
Paramètres système du module llm_base : adresse du fournisseur, clé d'accès (secrète) et modèle, réglés
base par base (voir specs/archive/reflexion_integration_llm.md §5, models/system_setting.py).
"""
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from backend.app.core.i18n import N_, _
from backend.app.core.models.system_setting import SystemSetting, declare_setting, declare_setting_section
from backend.app.core.modules import ModelExtension

# Pour mypy, l'extension est une sous-classe de la classe étendue ; à l'exécution, un ModelExtension
# (core/modules/extension.py, « Typage »).
if TYPE_CHECKING:
    _SystemSettingExtension = SystemSetting
else:
    _SystemSettingExtension = ModelExtension

# En fin de liste de l'écran des paramètres : après le dernier paramètre des modules présents (ancres
# de repli, même mécanisme que les autres modules, voir core/modules/extension.py::ordered_names).
# Valeurs d'une base neuve : Albert, la plateforme de la DINUM, fournisseur de la première version.
ALBERT_ENDPOINT = "https://albert.api.etalab.gouv.fr/v1"
ALBERT_DEFAULT_MODEL = "openweight-large"
# Deux millions de jetons : de l'ordre de vingt à quarante questions par jour, chacune pouvant
# demander plusieurs allers-retours avec les outils (l'historique est renvoyé à chaque fois).
DEFAULT_DAILY_TOKEN_QUOTA = "2000000"

SETTINGS_SECTION_ASSISTANT = declare_setting_section("assistant", N_("Assistant IA"), sequence=90)
LLM_ENDPOINT = declare_setting("LLM_ENDPOINT", N_("Adresse du fournisseur"),
                               after=["SIECLE_GROUP_EXPORT_SEQ", "SCHOOL_YEAR"], section=SETTINGS_SECTION_ASSISTANT,
                               default=ALBERT_ENDPOINT, help=N_("Adresse de l'API du fournisseur, jusqu'à /v1."))
LLM_API_KEY = declare_setting("LLM_API_KEY", N_("Clé d'accès"), secret=True, after="LLM_ENDPOINT", section=SETTINGS_SECTION_ASSISTANT)
LLM_MODEL = declare_setting("LLM_MODEL", N_("Modèle"), after="LLM_API_KEY", section=SETTINGS_SECTION_ASSISTANT,
                            default=ALBERT_DEFAULT_MODEL)
# Plafond de jetons (question et réponse) par compte et par jour ; 0 = sans plafond (models/usage.py).
LLM_DAILY_TOKEN_QUOTA = declare_setting("LLM_DAILY_TOKEN_QUOTA", N_("Jetons par compte et par jour"),
                                        after="LLM_MODEL", section=SETTINGS_SECTION_ASSISTANT, value_type="number",
                                        unit=N_("jetons / jour"), default=DEFAULT_DAILY_TOKEN_QUOTA,
                                        help=N_("Plafond de jetons (question et réponse) par compte et par jour. 0 : sans plafond."))
DEFAULTS = [(LLM_ENDPOINT, ALBERT_ENDPOINT), (LLM_API_KEY, ""), (LLM_MODEL, ALBERT_DEFAULT_MODEL),
            (LLM_DAILY_TOKEN_QUOTA, DEFAULT_DAILY_TOKEN_QUOTA)]


class SystemSettingLlm(_SystemSettingExtension):
    __extends__ = SystemSetting

    @classmethod
    def _validate_value_for_key(cls, db, key, value, **kwargs):
        super()._validate_value_for_key(db, key, value, **kwargs)
        key = key.value if hasattr(key, "value") else key
        if key == LLM_ENDPOINT and value:
            parsed = urlparse(str(value))
            if parsed.scheme not in ("https", "http") or not parsed.netloc:
                raise ValueError(_("L'adresse du fournisseur doit être une URL complète (ex : {example}).", example=ALBERT_ENDPOINT))
            # Liste blanche de l'instance (llm_base.allowed_hosts) : l'établissement choisit parmi
            # les fournisseurs que le super-administrateur a retenus (SEC-4 « SSRF », config.py).
            from backend.app.modules.llm_base.provider import allowed_hosts_label, endpoint_allowed
            if not endpoint_allowed(str(value)):
                raise ValueError(_(
                    "Ce fournisseur n'est pas autorisé sur cette instance. Fournisseurs possibles : {hosts}. Pour en ajouter un, adressez-vous au super-administrateur (llm_base.allowed_hosts).",
                    hosts=allowed_hosts_label(),
                ))
        if key == LLM_DAILY_TOKEN_QUOTA and str(value or "").strip() not in ("",):
            if not str(value).strip().isdigit():
                raise ValueError(_("Le quota de l'assistant est un nombre entier de jetons (0 : sans plafond)."))

    # Changer l'adresse du fournisseur EFFACE la clé d'accès. Le relais envoie la clé à l'adresse
    # configurée (en-tête Authorization, provider.py::_headers) : sans cet effacement, qui peut modifier
    # les paramètres sans pouvoir lire la clé (elle est masquée) n'aurait qu'à mettre l'adresse de son
    # propre serveur pour la recevoir à la question suivante. Une clé ne vaut de toute façon que chez
    # son fournisseur. Couvre les trois façons d'obtenir une nouvelle adresse : modifier la valeur,
    # recréer la ligne après l'avoir supprimée, renommer une autre ligne en LLM_ENDPOINT.
    @classmethod
    def create(cls, db, vals: dict, **kwargs):
        record = super().create(db, vals, **kwargs)
        if _key_name(vals.get("key")) == LLM_ENDPOINT:
            _clear_api_key(db)
        return record

    def update(self, db, vals: dict, **kwargs):
        old_key, old_endpoint = self.key, _normalized_endpoint(self.value)
        new_key = _key_name(vals.get("key", old_key))
        new_endpoint = _normalized_endpoint(vals.get("value", self.value))
        record = super().update(db, vals, **kwargs)
        if new_key == LLM_ENDPOINT and (old_key != LLM_ENDPOINT or new_endpoint != old_endpoint):
            _clear_api_key(db)
        return record


def _key_name(key) -> str:
    return key.value if hasattr(key, "value") else key


def _normalized_endpoint(value) -> str:
    # La barre finale ne change pas l'adresse réellement appelée (provider.py::read_config).
    return str(value or "").strip().rstrip("/")


def _clear_api_key(db) -> None:
    from backend.app.core.system_mode import sudo

    # Mode système : qui change l'adresse n'a pas forcément le droit d'écrire la clé.
    with sudo(db) as sdb:
        setting = sdb.query(SystemSetting).filter(SystemSetting.key == LLM_API_KEY).first()
        if setting is not None and setting.value:
            setting.update(sdb, {"value": ""})
