"""
Paramètres système (`SystemSetting`) : une table clé/valeur du SOCLE, que tous les modules utilisent
(voir specs/archive/plan_modularite.md § 5.12, architecture.md § 28.I).

Le socle garde la table, l'écran « Paramètres système », la lecture et l'écriture d'une valeur, et le
refus d'une clé que personne n'a déclarée. Chaque module déclare ses clés (`declare_setting` : libellé,
caractère obligatoire ou non modifiable, place dans la liste) et ajoute ses contrôles en étendant
`SystemSetting` (`_validate_value_for_key`, `create`, `update`, `delete`, avec `super()`).

Ce qui est publié à l'écran — liste des clés et libellés, champs obligatoires et en lecture seule —
est calculé à partir des déclarations, dans leur ordre.

Type de saisie (`declare_setting(..., value_type=..., options=...)`) : « text » par défaut, « boolean »
(valeur `true` / `false`), « number » (entier positif) ou « select » (une des `options`, liste de
`{value, label}`). Publié à l'écran (widget SystemSettingValueField.vue : case à cocher, nombre, liste
déroulante) et contrôlé à l'écriture : chaque module déclare entièrement ses paramètres, l'interface
n'en tient aucune liste.

Paramètre **secret** (`declare_setting(..., secret=True)`, ex. une clé d'API) : sa valeur ne quitte
jamais le serveur. L'API la renvoie masquée (`mask_secret_value`), refuse de la retrouver par un
filtre, et le code serveur la lit en clair avec `get_system_setting_value`. Voir architecture.md
§ 28.I.
"""
import enum
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.models.base import Base, constrains
from backend.app.core.i18n import _, N_


@dataclass
class SettingDeclaration:
    key: str
    label: str
    module: str
    required: bool = False
    read_only: bool = False
    secret: bool = False
    value_type: str = "text"
    options: Optional[list] = None


VALUE_TYPES = ("text", "boolean", "number", "select")
_DECLARATIONS: dict[str, SettingDeclaration] = {}
_PLACES: dict[str, Any] = {}


def declare_setting(key: str, label: str, *, required: bool = False, read_only: bool = False, secret: bool = False,
                    after: Any = None, value_type: str = "text", options: Optional[list] = None) -> str:
    """
    Déclare une clé de paramètre système. `after` : clé après laquelle la placer dans la liste (ou
    liste d'ancres de repli, voir core/modules/extension.py::ordered_names) — par défaut en fin.
    `secret` : valeur jamais renvoyée en clair par l'API (voir la docstring du fichier).
    `value_type` / `options` : type de saisie (voir la docstring du fichier).
    Retourne la clé, pour en faire une constante du module.
    """
    import inspect

    if value_type not in VALUE_TYPES:
        raise ValueError(f"Type de paramètre système inconnu : {value_type!r}.")
    if (value_type == "select") != bool(options):
        raise ValueError(f"Paramètre système {key} : des options pour une liste déroulante, et seulement pour elle.")

    frame = inspect.stack()[1]
    module = frame.frame.f_globals.get("__name__", "?")
    if key in _DECLARATIONS and _DECLARATIONS[key].module != module:
        raise ValueError(_("Paramètre système « {key} » déjà déclaré par {module}.", key=key, module=_DECLARATIONS[key].module))
    _DECLARATIONS[key] = SettingDeclaration(key, label, module, required, read_only, secret, value_type, options)
    if after is not None:
        _PLACES[key] = after
    return key


def declared_settings() -> list[SettingDeclaration]:
    from backend.app.core.modules import ordered_names

    names = list(_DECLARATIONS)
    return [_DECLARATIONS[name] for name in ordered_names(names, {k: v for k, v in _PLACES.items() if k in names})]


def secret_setting_keys() -> list[str]:
    return [declaration.key for declaration in declared_settings() if declaration.secret]


# Longueur à partir de laquelle les 4 derniers caractères d'un secret sont montrés, pour que
# l'administrateur reconnaisse la clé enregistrée : en deçà, ils en dévoileraient une trop grande part.
_SECRET_SUFFIX_MIN_LENGTH = 16
_SECRET_MASK = "••••"


def setting_value_types() -> dict:
    """Type de saisie des clés qui en ont un (hors texte), publié au widget : `{clé: {type, options}}`."""
    types = {}
    for declaration in declared_settings():
        if declaration.value_type != "text":
            entry = {"type": declaration.value_type}
            if declaration.options:
                entry["options"] = declaration.options
            types[declaration.key] = entry
    return types


def mask_secret_value(value: Optional[str]) -> str:
    """Forme publiée d'une valeur secrète : vide si aucune valeur, sinon un masque."""
    if not value:
        return ""
    if len(value) >= _SECRET_SUFFIX_MIN_LENGTH:
        return _SECRET_MASK + value[-4:]
    return _SECRET_MASK * 2


_KEY_ENUM_CACHE: dict = {}


def setting_key_enum():
    """Type publié de la clé : une énumération des clés déclarées, dans leur ordre (schéma OpenAPI)."""
    keys = tuple(declaration.key for declaration in declared_settings())
    if keys not in _KEY_ENUM_CACHE:
        _KEY_ENUM_CACHE[keys] = enum.Enum("SystemSettingKey", {key: key for key in keys}, type=str)
    return _KEY_ENUM_CACHE[keys]


def _key_options():
    return [{"value": d.key, "label": d.label} for d in declared_settings()]


def _keys_expression(attribute: str) -> str:
    keys = ", ".join(f"'{d.key}'" for d in declared_settings() if getattr(d, attribute))
    return f"[{keys}].includes(model.key)"


class SystemSetting(Base):
    __tablename__ = "system_settings"
    # Jamais dupliqué seul (architecture.md § 15.AM) : une seule ligne par clé.
    __copyable__ = False

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Simple texte en base (la liste des clés appartient aux modules) ; même longueur qu'avant, et
    # publié comme une énumération des clés déclarées (`python_type`, voir generic.py).
    key: Mapped[str] = mapped_column(String(49), index=True, unique=True, nullable=False, info={
        "label": N_("Paramètre système"),
        "type": "select",
        "options": _key_options,
        "python_type": setting_key_enum,
    })
    value: Mapped[str] = mapped_column(Text, nullable=False, info={
        "label": N_("Valeur"), "placeholder": N_("ex: 30"), "widget": "system_setting_value",
        # Requis uniquement pour les paramètres qui doivent toujours porter une valeur exploitable
        # (voir architecture.md §15.F.bis) — un seul champ `value` partagé par toutes les clés, donc
        # une expression PAR LIGNE plutôt qu'un `required` statique qui s'appliquerait à toutes.
        # Calculée à partir des déclarations (declare_setting(..., required=True)).
        "requiredExpr": lambda: _keys_expression("required"),
        # Paramètres gérés par un assistant ou un traitement (déclarés read_only=True) : restriction
        # d'interface (readOnlyExpr, comme toute colonne — voir architecture.md §15.E) ; l'API
        # générique reste fonctionnelle pour l'admin et les scripts.
        "readOnlyExpr": lambda: _keys_expression("read_only"),
        # Clés secrètes : le widget (SystemSettingValueField.vue) propose une saisie masquée, sans
        # jamais recevoir la valeur (voir _api_masked_values).
        # Type de saisie de chaque clé (declare_setting(..., value_type=...)) : case à cocher, nombre
        # ou liste déroulante ; texte libre pour les autres.
        "widgetParams": lambda: {"secretKeys": secret_setting_keys(), "valueTypes": setting_value_types()},
    })

    @property
    def display_name(self) -> str:
        """Nom calculé (architecture.md § 15.AN) : le libellé déclaré du paramètre (« Pas horaire
        standard… »), traduit ; à défaut, sa clé."""
        from backend.app.core.i18n import translate_detail
        declaration = _DECLARATIONS.get(self.key)
        return translate_detail(declaration.label) if declaration is not None else (self.key or str(self.id or ""))

    @constrains("key")
    def _check_key_is_declared(self, db):
        if self.key not in _DECLARATIONS:
            raise ValueError(_("Paramètre système inconnu : « {key} » (aucun module ne le déclare).", key=self.key))

    def _api_masked_values(self) -> dict:
        """
        Champs à remplacer avant de quitter le serveur (api/generic.py::sqla_to_dict). En retour,
        un masque renvoyé tel quel par le client est ignoré à l'écriture (make_update_endpoint).
        """
        if self.key in secret_setting_keys():
            return {"value": mask_secret_value(self.value)}
        return {}

    @classmethod
    def _apply_domain(cls, query, domain: dict):
        # Filtrer sur la valeur reviendrait à deviner un secret par essais successifs : un filtre
        # sur `value` ne trouve jamais une ligne secrète.
        query = super()._apply_domain(query, domain)
        if "value" in domain and secret_setting_keys():
            query = query.filter(cls.key.notin_(secret_setting_keys()))
        return query

    @classmethod
    def get_system_setting_value(cls, db, key: str) -> str:
        from backend.app.core.system_mode import sudo

        # Seule la colonne `value` est lue, pas l'objet entier : cette lecture sert aussi au schéma
        # de l'API, construit au chargement, AVANT la mise à niveau de la base par défaut — lire
        # toutes les colonnes faisait échouer le démarrage dès qu'une colonne était ajoutée au
        # socle (constaté avec `external_id`, architecture.md § 29.H).
        # Lu en mode système, comme `ir.config_parameter.get_param` chez Odoo : un paramètre sert
        # le calcul de l'application, quel que soit le droit de l'utilisateur sur cet écran.
        with sudo(db) as sdb:
            return sdb.execute(select(cls.value).where(cls.key == key).limit(1)).scalar()

    @classmethod
    def _validate_value_for_key(cls, db, key, value, bypass_grid_checks: bool = False, **kwargs):
        """
        Contrôle d'une valeur selon sa clé — point d'extension des modules (voir la docstring du
        fichier). Ici, le contrôle du type déclaré ; une valeur vide reste permise (le caractère
        obligatoire est l'affaire de `required`).
        """
        key = key.value if hasattr(key, "value") else key
        declaration = _DECLARATIONS.get(key)
        if declaration is None or value is None or str(value) == "":
            return
        text_value = str(value)
        if declaration.value_type == "boolean" and text_value not in ("true", "false"):
            raise ValueError(_("Le paramètre « {key} » attend « true » ou « false ».", key=key))
        if declaration.value_type == "number" and not text_value.isdigit():
            raise ValueError(_("Le paramètre « {key} » attend un nombre entier positif.", key=key))
        if declaration.value_type == "select" and text_value not in [str(option["value"]) for option in declaration.options]:
            allowed = ", ".join(str(option["value"]) for option in declaration.options)
            raise ValueError(_("Valeur invalide pour le paramètre « {key} » : valeurs permises {values}.", key=key, values=allowed))

    @classmethod
    def create(cls, db, vals: dict, bypass_grid_checks: bool = False, **kwargs):
        if vals.get("key") is not None and vals.get("value") is not None:
            cls._validate_value_for_key(db, vals["key"], vals["value"], bypass_grid_checks=bypass_grid_checks)
        return super().create(db, vals)

    def update(self, db, vals: dict, bypass_grid_checks: bool = False, **kwargs):
        if self.key in secret_setting_keys():
            if 'key' in vals and vals['key'] != self.key:
                # Sous une autre clé, la valeur deviendrait lisible.
                raise ValueError(_("La clé d'un paramètre secret ne peut pas être changée : supprimez-le puis créez l'autre."))
        if 'value' in vals and str(vals['value']) != str(self.value):
            self._validate_value_for_key(db, self.key, vals['value'], bypass_grid_checks=bypass_grid_checks)
        return super().update(db, vals)
