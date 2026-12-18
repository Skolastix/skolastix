"""
Paramètres système (`SystemSetting`) : une table clé/valeur du SOCLE, que tous les modules utilisent
(voir plan_modularite.md § 5.12, architecture.md § 28.I).

Le socle garde la table, l'écran « Paramètres système », la lecture et l'écriture d'une valeur, et le
refus d'une clé que personne n'a déclarée. Chaque module déclare ses clés (`declare_setting` : libellé,
caractère obligatoire ou non modifiable, place dans la liste) et ajoute ses contrôles en étendant
`SystemSetting` (`_validate_value_for_key`, `create`, `update`, `delete`, avec `super()`).

Ce qui est publié à l'écran — liste des clés et libellés, champs obligatoires et en lecture seule —
est calculé à partir des déclarations, dans leur ordre.
"""
import enum
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base, constrains
from backend.app.core.i18n import _, N_


@dataclass
class SettingDeclaration:
    key: str
    label: str
    module: str
    required: bool = False
    read_only: bool = False


_DECLARATIONS: dict[str, SettingDeclaration] = {}
_PLACES: dict[str, Any] = {}


def declare_setting(key: str, label: str, *, required: bool = False, read_only: bool = False, after: Any = None) -> str:
    """
    Déclare une clé de paramètre système. `after` : clé après laquelle la placer dans la liste (ou
    liste d'ancres de repli, voir core/modules/extension.py::ordered_names) — par défaut en fin.
    Retourne la clé, pour en faire une constante du module.
    """
    import inspect

    frame = inspect.stack()[1]
    module = frame.frame.f_globals.get("__name__", "?")
    if key in _DECLARATIONS and _DECLARATIONS[key].module != module:
        raise ValueError(_("Paramètre système « {key} » déjà déclaré par {module}.", key=key, module=_DECLARATIONS[key].module))
    _DECLARATIONS[key] = SettingDeclaration(key, label, module, required, read_only)
    if after is not None:
        _PLACES[key] = after
    return key


def declared_settings() -> list[SettingDeclaration]:
    from backend.app.core.modules import ordered_names

    names = list(_DECLARATIONS)
    return [_DECLARATIONS[name] for name in ordered_names(names, {k: v for k, v in _PLACES.items() if k in names})]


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
    })

    @constrains("key")
    def _check_key_is_declared(self, db):
        if self.key not in _DECLARATIONS:
            raise ValueError(_("Paramètre système inconnu : « {key} » (aucun module ne le déclare).", key=self.key))

    @classmethod
    def get_system_setting_value(cls, db, key: str) -> str:
        setting = db.query(cls).filter(cls.key == key).first()
        return setting.value if setting else None

    @classmethod
    def _validate_value_for_key(cls, db, key, value, bypass_grid_checks: bool = False, **kwargs):
        """Contrôle d'une valeur selon sa clé — point d'extension des modules (voir la docstring du fichier)."""

    @classmethod
    def create(cls, db, vals: dict, bypass_grid_checks: bool = False, **kwargs):
        if vals.get("key") is not None and vals.get("value") is not None:
            cls._validate_value_for_key(db, vals["key"], vals["value"], bypass_grid_checks=bypass_grid_checks)
        return super().create(db, vals)

    def update(self, db, vals: dict, bypass_grid_checks: bool = False, **kwargs):
        if 'value' in vals and str(vals['value']) != str(self.value):
            self._validate_value_for_key(db, self.key, vals['value'], bypass_grid_checks=bypass_grid_checks)
        return super().update(db, vals)
