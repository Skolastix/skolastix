"""
Paramètres système du module llm_base : adresse du fournisseur, clé d'accès (secrète) et modèle, réglés
base par base (voir specs/reflexion_integration_llm.md §5, models/system_setting.py).
"""
from urllib.parse import urlparse

from backend.app.core.i18n import _, N_
from backend.app.core.modules import ModelExtension
from backend.app.core.models.system_setting import SystemSetting, declare_setting

# En fin de liste de l'écran des paramètres : après le dernier paramètre des modules présents (ancres
# de repli, même mécanisme que les autres modules, voir core/modules/extension.py::ordered_names).
LLM_ENDPOINT = declare_setting("LLM_ENDPOINT", N_("[Assistant] : adresse du fournisseur (jusqu'à /v1)"),
                               after=["SIECLE_GROUP_EXPORT_SEQ", "SCHOOL_YEAR"])
LLM_API_KEY = declare_setting("LLM_API_KEY", N_("[Assistant] : clé d'accès"), secret=True, after="LLM_ENDPOINT")
LLM_MODEL = declare_setting("LLM_MODEL", N_("[Assistant] : modèle"), after="LLM_API_KEY")
# Plafond de jetons (question et réponse) par compte et par jour ; 0 = sans plafond (models/usage.py).
LLM_DAILY_TOKEN_QUOTA = declare_setting("LLM_DAILY_TOKEN_QUOTA", N_("[Assistant] : jetons par compte et par jour (0 = sans plafond)"),
                                        after="LLM_MODEL")

# Valeurs d'une base neuve : Albert, la plateforme de la DINUM, fournisseur de la première version.
ALBERT_ENDPOINT = "https://albert.api.etalab.gouv.fr/v1"
ALBERT_DEFAULT_MODEL = "openweight-large"
# Deux millions de jetons : de l'ordre de vingt à quarante questions par jour, chacune pouvant
# demander plusieurs allers-retours avec les outils (l'historique est renvoyé à chaque fois).
DEFAULT_DAILY_TOKEN_QUOTA = "2000000"
DEFAULTS = [(LLM_ENDPOINT, ALBERT_ENDPOINT), (LLM_API_KEY, ""), (LLM_MODEL, ALBERT_DEFAULT_MODEL),
            (LLM_DAILY_TOKEN_QUOTA, DEFAULT_DAILY_TOKEN_QUOTA)]


class SystemSettingLlm(ModelExtension):
    __extends__ = SystemSetting

    @classmethod
    def _validate_value_for_key(cls, db, key, value, **kwargs):
        super()._validate_value_for_key(db, key, value, **kwargs)
        key = key.value if hasattr(key, "value") else key
        if key == LLM_ENDPOINT and value:
            parsed = urlparse(str(value))
            if parsed.scheme not in ("https", "http") or not parsed.netloc:
                raise ValueError(_("L'adresse du fournisseur doit être une URL complète (ex : {example}).", example=ALBERT_ENDPOINT))
        if key == LLM_DAILY_TOKEN_QUOTA and str(value or "").strip() not in ("",):
            if not str(value).strip().isdigit():
                raise ValueError(_("Le quota de l'assistant est un nombre entier de jetons (0 : sans plafond)."))
