"""
Extension d'un modèle existant par un module : `ModelExtension` (voir specs/archive/plan_modularite.md § 5.3).

```python
class MaterialSerial(ModelExtension):
    __extends__ = Material

    serial_number = mapped_column(String(50), nullable=True, info={"label": "N° de série", "after": "code"})

    def update(self, db, vals, **kwargs):
        ...
        return super().update(db, vals, **kwargs)
```

La classe étendue **reste le même objet Python** : tous les `from … import Material` existants voient
l'extension. Le mécanisme, à la façon d'Odoo, empile des couches :

- les **champs** (colonnes, relations, champs dérivés, champs calculés exposés) sont ajoutés à la
  classe elle-même — SQLAlchemy accepte qu'on ajoute un attribut mappé à une classe déjà déclarée ;
- les **méthodes et attributs** de l'extension passent devant ceux de la classe : l'extension est
  insérée en tête de `__bases__`. Ce que la classe définissait elle-même sous le même nom est déplacé
  dans une couche intermédiaire, placée juste derrière l'extension, et la cellule `__class__` de ces
  fonctions est réécrite pour que leur propre `super()` continue de viser la suite de la chaîne.

Résultat, pour deux modules qui étendent `Material.update` :
`Material → Ext2 → Ext1 → couche d'origine → Base`, et chaque `super().update()` passe au suivant.

Règles imposées, contrôlées à la déclaration (une violation empêche le démarrage) :

1. une colonne ajoutée est facultative (`nullable`) ou a une valeur par défaut en base (`server_default`) ;
2. une méthode surchargée relaie `**kwargs` ;
3. deux modules n'ajoutent pas le même champ au même modèle ;
4. un champ ajouté indique sa place : `info={"after": "<champ>"}` (`None` : en fin de liste), ou
   `info={"before": "<champ>"}` pour le premier champ d'un genre (aucun champ ne le précède) ;
5. un module ne redéfinit pas un champ existant (pour un libellé ou un caractère obligatoire, il agit
   sur l'écran ou ajoute une règle `@constrains`).

Typage (mypy, specs/architecture/09-tests.md § M). mypy ne voit pas ce que fait `apply_extension` :
il ne connaît ni la fusion de deux classes, ni une classe de base calculée. Deux déclarations, vues
de lui seul, le lui disent :

- **dans l'extension**, sa classe de base est, pour mypy, la classe étendue — champs, méthodes et
  `super()` de `Material` vus sur `self` et `cls` ; à l'exécution, rien ne change :

      if TYPE_CHECKING:
          _MaterialExtension = Material
      else:
          _MaterialExtension = ModelExtension

      class MaterialSerial(_MaterialExtension):
          __extends__ = Material

  Une extension qui a besoin de ce qu'un module dont elle dépend a déjà ajouté prend pour base,
  sous `TYPE_CHECKING`, l'extension de ce module (`SystemSettingSiecle` part de
  `SystemSettingSchool`) : à l'exécution, l'ordre des dépendances garantit qu'elle est appliquée ;
- **ailleurs**, un fichier qui lit un champ ajouté (`School.uai`) importe, pour mypy seulement,
  l'extension sous le nom du modèle :

      if TYPE_CHECKING:
          from backend.app.modules.base_school_french.models.school import SchoolFrench as School
      else:
          from backend.app.modules.base_school.models.school import School

  C'est exact : à l'exécution, `School` porte bien ces champs dès que le module est chargé.
  Dans le fichier même de l'extension, où le nom du modèle désigne sa classe de base, un alias de
  fin de fichier en tient lieu (`_PlannedService`, timetable_preparation/models/service_planning.py).
"""
from __future__ import annotations

import inspect
import types
from typing import Any, Optional

from backend.app.core.images import binary_field_companions
from backend.app.core.modules.manifest import ModuleError

# Attributs propres à toute classe Python : jamais traités comme des surcharges.
_PYTHON_INTERNALS = {
    "__module__", "__qualname__", "__doc__", "__dict__", "__weakref__", "__extends__",
    "__annotations__", "__firstlineno__", "__static_attributes__", "__orig_bases__",
    "__parameters__", "__type_params__", "__annotate__", "__annotate_func__",
    "__annotations_cache__",
}

# Collections de champs d'un TransientModel, complétées (pas remplacées) par une extension.
_TRANSIENT_FIELD_ATTRS = ("_fields", "_field_info")


def module_of(cls: type) -> str:
    """Nom du module (au sens Skolastix) qui définit `cls`, déduit de son paquet Python."""
    parts = cls.__module__.split(".")
    if parts[:3] == ["backend", "app", "modules"] and len(parts) > 3:
        return parts[3]
    return cls.__module__


def field_order(cls: type) -> dict[str, Any]:
    """Places déclarées par les extensions (`info["after"]`), dans l'ordre où elles ont été appliquées."""
    return cls.__dict__.get("__extension_field_after__", {})


def field_place(info: dict) -> Any:
    """
    Place déclarée par un champ ajouté : l'ancre de `info["after"]` (un nom, une liste d'ancres de
    repli, ou `None` pour la fin), ou `{"before": <nom>}` pour `info["before"]` — utile au premier
    champ d'un genre, qu'aucun champ ne précède.
    """
    if "after" in info:
        return info["after"]
    return {"before": info["before"]}


def ordered_names(names: list[str], after: dict[str, Any]) -> list[str]:
    """
    Ordonne une liste de noms de champs en tenant compte des places déclarées par les extensions :
    un champ présent dans `after` est retiré de sa position naturelle (la fin, puisqu'il a été ajouté
    après coup) puis inséré juste après le champ désigné, ou en fin de liste pour `None`. Appliqué
    dans l'ordre des extensions ; un champ dont l'ancre est elle-même un champ ajouté plus tard (par
    un module chargé après) attend qu'elle soit placée, ce qui permet de se placer après le champ
    d'un autre module quel que soit leur ordre de chargement.
    """
    placed = [name for name in names if name not in after]
    pending = []
    for name, anchor in after.items():
        if name not in names:
            continue
        before = isinstance(anchor, dict)
        if before:
            anchor = anchor["before"]
        if isinstance(anchor, (list, tuple)):
            # Ancres de repli : la première qui existe (un champ d'un module facultatif peut manquer).
            anchor = next((candidate for candidate in anchor if candidate in names), None)
        pending.append((name, anchor, before))
    while pending:
        remaining = []
        for name, anchor, before in pending:
            if anchor is None or anchor in placed:
                if anchor is None:
                    placed.append(name)
                else:
                    placed.insert(placed.index(anchor) + (0 if before else 1), name)
            elif anchor in names:
                remaining.append((name, anchor, before))
            else:
                placed.append(name)
        if len(remaining) == len(pending):
            placed.extend(name for name, _, _ in remaining)
            break
        pending = remaining
    return placed


def _is_mapped_field(value: Any) -> bool:
    from sqlalchemy import Column
    from sqlalchemy.orm import MappedColumn, RelationshipProperty
    from sqlalchemy.orm.properties import ColumnProperty

    return isinstance(value, (Column, MappedColumn, RelationshipProperty, ColumnProperty))


def _is_derived_field(value: Any) -> bool:
    """related_field ou champ calculé exposé (@exposed)."""
    if getattr(value, "_is_related", False):
        return True
    if getattr(value, "_is_exposed", False):
        return True
    fget = getattr(value, "fget", None)
    return bool(fget is not None and getattr(fget, "_is_exposed", False))


def _field_info(value: Any) -> dict:
    from sqlalchemy.orm import MappedColumn

    if isinstance(value, MappedColumn):
        return value.column.info
    info = getattr(value, "info", None)
    return info if isinstance(info, dict) else {}


def _column_of(value: Any):
    from sqlalchemy import Column
    from sqlalchemy.orm import MappedColumn

    if isinstance(value, MappedColumn):
        return value.column
    if isinstance(value, Column):
        return value
    return None


def _existing_field_names(target: type) -> set[str]:
    names: set[str] = set()
    mapper = getattr(target, "__mapper__", None)
    if mapper is not None:
        # `_props` et non `attrs` : `attrs` déclencherait la configuration des mappers, prématurée
        # tant que tous les modules ne sont pas chargés (relations encore incomplètes).
        names |= set(mapper._props.keys())
        names |= {column.key for column in getattr(target, "__table__").columns}
    names |= set(getattr(target, "_fields", []) or [])
    names |= set(getattr(target, "_extra_fields", []) or [])
    return names


def _accepts_var_keyword(value: Any) -> bool:
    func = value.__func__ if isinstance(value, (classmethod, staticmethod)) else value
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return True
    return any(p.kind is inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())


def _retarget_class_cell(value: Any, old: type, new: type) -> None:
    """Réécrit la cellule `__class__` (celle de `super()` sans argument) d'une fonction déplacée."""
    func = value
    if isinstance(value, (classmethod, staticmethod)):
        func = value.__func__
    elif isinstance(value, property):
        for accessor in (value.fget, value.fset, value.fdel):
            if accessor is not None:
                _retarget_class_cell(accessor, old, new)
        return
    func = getattr(func, "fget", func)  # hybrid_property
    if not isinstance(func, types.FunctionType):
        return
    code = func.__code__
    if "__class__" in code.co_freevars and func.__closure__:
        cell = func.__closure__[code.co_freevars.index("__class__")]
        if cell.cell_contents is old:
            cell.cell_contents = new


def _rebind_class_cell(value: Any, old: type, new: type) -> Any:
    """
    Copie d'une fonction de l'extension dont la cellule `__class__` désigne `new` au lieu de `old`.
    Une copie, et non une réécriture en place : la classe d'extension est encore en cours de
    création quand elle s'applique (Python vérifie ensuite que sa cellule la désigne bien).
    """
    if isinstance(value, classmethod):
        return classmethod(_rebind_class_cell(value.__func__, old, new))
    if isinstance(value, staticmethod):
        return staticmethod(_rebind_class_cell(value.__func__, old, new))
    if isinstance(value, property):
        fget, fset, fdel = (_rebind_class_cell(f, old, new) if f else None for f in (value.fget, value.fset, value.fdel))
        return type(value)(fget, fset, fdel, value.__doc__)
    if not isinstance(value, types.FunctionType):
        return value
    code = value.__code__
    if "__class__" not in code.co_freevars or not value.__closure__:
        return value
    index = code.co_freevars.index("__class__")
    if value.__closure__[index].cell_contents is not old:
        return value
    closure = tuple(
        types.CellType(new) if i == index else cell for i, cell in enumerate(value.__closure__)
    )
    copy = types.FunctionType(code, value.__globals__, value.__name__, value.__defaults__, closure)
    copy.__kwdefaults__ = value.__kwdefaults__
    copy.__qualname__ = value.__qualname__
    copy.__doc__ = value.__doc__
    copy.__dict__.update(value.__dict__)
    copy.__annotations__ = getattr(value, "__annotations__", {})
    return copy


# Champs ajoutés par module, par modèle : {modèle: {champ: module}} — règle 3.
_FIELD_OWNERS: dict[type, dict[str, str]] = {}
# Extensions appliquées, dans l'ordre : {modèle: [(module, extension)]} — sert à l'outil d'inspection.
APPLIED: dict[type, list[tuple[str, type]]] = {}


def apply_extension(target: type, extension: type) -> None:
    from backend.app.core.models.base import TransientModel

    module = module_of(extension)
    label = f"Module « {module} », extension {extension.__name__} de {target.__name__}"
    is_transient = isinstance(target, type) and issubclass(target, TransientModel)
    existing = _existing_field_names(target)
    owners = _FIELD_OWNERS.setdefault(target, {})
    if "_unique" in extension.__dict__:
        # Une contrainte en base vaut pour toute la base, alors qu'un module s'active base par base
        # (core/modules/activation.py) : elle ne se retirerait pas avec lui. Un `@constrains` le peut.
        raise ModuleError(
            f"{label} : un module ne déclare pas de règle d'unicité (`_unique`) sur le modèle d'un autre ; "
            "utiliser une règle `@constrains`."
        )

    fields: dict[str, Any] = {}
    overrides: dict[str, Any] = {}
    for name, value in list(extension.__dict__.items()):
        if name in _PYTHON_INTERNALS:
            continue
        if is_transient and name in _TRANSIENT_FIELD_ATTRS:
            continue
        if _is_mapped_field(value) or _is_derived_field(value):
            fields[name] = value
        else:
            overrides[name] = value

    # --- Champs ----------------------------------------------------------------------------
    for name, value in fields.items():
        if name in owners:
            raise ModuleError(f"{label} : le champ « {name} » est déjà ajouté par le module « {owners[name]} » (règle 3).")
        if name in existing or name in target.__dict__:
            raise ModuleError(f"{label} : le champ « {name} » existe déjà ; un module ne redéfinit pas un champ (règle 5).")
        info = _field_info(value)
        if "after" not in info and "before" not in info:
            raise ModuleError(f"{label} : le champ « {name} » doit indiquer sa place, info={{'after': …}} (règle 4).")
        column = _column_of(value)
        if column is not None and not column.nullable and column.server_default is None and not column.primary_key:
            raise ModuleError(
                f"{label} : la colonne « {name} » doit être facultative ou avoir un server_default (règle 1)."
            )

    if is_transient:
        _extend_transient_fields(target, extension, label, owners, module)

    # Champ calculé stocké (`@exposed(store=True)`, core/models/stored.py) : la propriété devient une
    # colonne (non nulle, avec une valeur par défaut en base : règle 1), ajoutée comme les autres.
    from backend.app.core.models.stored import declare_stored_field, is_stored_declaration

    for name, value in list(fields.items()):
        if not is_transient and is_stored_declaration(value):
            fields[name] = declare_stored_field(target, name, value)

    after_map = dict(target.__dict__.get("__extension_field_after__", {}))
    for name, value in fields.items():
        delattr(extension, name)
        # Champ binaire ajouté par un module : chargé à la demande, vignette d'une image (même
        # préparation qu'à la définition d'un modèle, core/images.py).
        companions = {} if is_transient else binary_field_companions(name, value)
        setattr(target, name, value)
        for companion_name, companion in companions.items():
            setattr(target, companion_name, companion)
            owners[companion_name] = module
        owners[name] = module
        after_map[name] = field_place(_field_info(value))
        if _is_derived_field(value):
            # `target` : un modèle SQL ou transitoire quelconque, d'où setattr (attributs de classe
            # posés à l'exécution, comme le fait CRUDMixin.__init_subclass__).
            if getattr(value, "_is_related", False):
                setattr(target, "_fields", list(target.__dict__.get("_fields", getattr(target, "_fields", []))) + [name])
            else:
                setattr(target, "_extra_fields", list(dict.fromkeys(list(getattr(target, "_extra_fields", [])) + [name])))
    if fields:
        setattr(target, "__extension_field_after__", after_map)

    # --- Méthodes et attributs ---------------------------------------------------------------
    for name in overrides:
        if name in existing and not name.startswith("__"):
            raise ModuleError(f"{label} : « {name} » est un champ existant ; un module ne le remplace pas (règle 5).")
    moved: dict[str, Any] = {}
    for name, value in overrides.items():
        if callable(getattr(target, name, None)) and not name.startswith("__") and isinstance(
            value, (types.FunctionType, classmethod, staticmethod)
        ):
            if not _accepts_var_keyword(value) and _takes_parameters(getattr(target, name)):
                raise ModuleError(f"{label} : la méthode « {name} » doit relayer **kwargs (règle 2).")
        if name in target.__dict__:
            moved[name] = target.__dict__[name]

    # Python n'accepte en tête de `__bases__` qu'une classe de même « disposition mémoire » que
    # l'actuelle : on insère donc une COPIE de l'extension, dérivée de la même racine sans
    # dictionnaire d'instance que la classe étendue (`Inspectable` pour un modèle SQLAlchemy,
    # `object` pour un TransientModel), et on réoriente vers elle le `super()` de ses fonctions.
    solid = _solid_parent(target)
    namespace = {k: v for k, v in extension.__dict__.items() if k not in ("__dict__", "__weakref__")}
    layer_of_extension = type(extension.__name__, (solid,), {})
    for name, value in namespace.items():
        type.__setattr__(layer_of_extension, name, _rebind_class_cell(value, extension, layer_of_extension))
    for name in _ACTIVATION_GATED_METHODS & overrides.keys():
        if callable(getattr(target, name, None)):
            type.__setattr__(
                layer_of_extension, name,
                _gate_by_activation(layer_of_extension, name, layer_of_extension.__dict__[name], module),
            )
    new_bases = [layer_of_extension]
    if moved:
        layer = type(f"{target.__name__}__before_{module}", (solid,), {"__module__": target.__module__})
        for name, value in moved.items():
            delattr(target, name)
            setattr(layer, name, value)
            _retarget_class_cell(value, target, layer)
        new_bases.append(layer)
    target.__bases__ = tuple(new_bases) + target.__bases__
    APPLIED.setdefault(target, []).append((module, layer_of_extension))


# Points d'entrée d'écriture dont la surcharge par un module se retire quand ce module est désactivé
# dans la base de la session (audit d'architecture, MOD-1) : la surcharge passe alors directement la
# main à la couche du dessous. Les contrôles `@constrains` suivent la même règle, dans
# `CRUDMixin._run_constraints`. Les autres méthodes restent celles du module chargé : une base qui
# le désactive n'en reçoit ni l'API, ni les écrans, ni les champs (core/modules/activation.py).
_ACTIVATION_GATED_METHODS = frozenset({"create", "update", "delete", "copy", "default_get", "delete_confirmations"})


def _module_inactive_in(module: str, db: Any) -> bool:
    from sqlalchemy.orm import Session

    from backend.app.core.modules.activation import inactive_modules

    return isinstance(db, Session) and module in inactive_modules(db)


def _gate_by_activation(layer: type, name: str, value: Any, module: str) -> Any:
    """
    Surcharge `name` de la couche `layer` (module `module`), qui s'efface quand le module est
    désactivé dans la base de la session reçue en premier argument (`db`) : l'appel passe alors à
    `super(layer, …)`, c'est-à-dire à la définition du dessous, comme si le module n'était pas là.
    """
    import functools

    if isinstance(value, classmethod):
        function = value.__func__

        @functools.wraps(function)
        def gated_classmethod(cls, *args, **kwargs):
            db = args[0] if args else kwargs.get("db")
            if _module_inactive_in(module, db):
                return getattr(super(layer, cls), name)(*args, **kwargs)
            return function(cls, *args, **kwargs)

        return classmethod(gated_classmethod)
    if isinstance(value, types.FunctionType):
        @functools.wraps(value)
        def gated_method(self, *args, **kwargs):
            db = args[0] if args else kwargs.get("db")
            if _module_inactive_in(module, db):
                return getattr(super(layer, self), name)(*args, **kwargs)
            return value(self, *args, **kwargs)

        return gated_method
    return value


def _solid_parent(target: type) -> type:
    """Première classe de la chaîne `__base__` sans dictionnaire d'instance (voir apply_extension)."""
    base = target.__base__
    while base is not None and base.__dictoffset__ != 0 and base.__base__ is not None:
        base = base.__base__
    return base or object


def _takes_parameters(method: Any) -> bool:
    """Une méthode sans aucun paramètre (hors self/cls) n'a rien à relayer : la règle 2 ne s'applique pas."""
    func = getattr(method, "__func__", method)
    try:
        parameters = list(inspect.signature(func).parameters.values())
    except (TypeError, ValueError):
        return True
    if parameters and parameters[0].name in ("self", "cls"):
        parameters = parameters[1:]
    return bool(parameters)


def _extend_transient_fields(target, extension, label, owners, module) -> None:
    """Champs d'un TransientModel : listes `_fields` et `_field_info` complétées, places comprises."""
    added = list(extension.__dict__.get("_fields", []))
    info = dict(extension.__dict__.get("_field_info", {}))
    if not added and not info:
        return
    current = list(target.__dict__.get("_fields", getattr(target, "_fields", [])))
    after_map = dict(target.__dict__.get("__extension_field_after__", {}))
    for name in added:
        if name in owners:
            raise ModuleError(f"{label} : le champ « {name} » est déjà ajouté par le module « {owners[name]} » (règle 3).")
        if name in current:
            raise ModuleError(f"{label} : le champ « {name} » existe déjà (règle 5).")
        if "after" not in info.get(name, {}) and "before" not in info.get(name, {}):
            raise ModuleError(f"{label} : le champ « {name} » doit indiquer sa place, _field_info['{name}']['after'] (règle 4).")
        owners[name] = module
        after_map[name] = field_place(info[name])
    merged_info = dict(target.__dict__.get("_field_info", getattr(target, "_field_info", {})))
    for name, field_info in info.items():
        merged_info[name] = {**merged_info.get(name, {}), **field_info}
    target._fields = ordered_names(current + added, {n: after_map[n] for n in added})
    target._field_info = merged_info
    target.__extension_field_after__ = after_map
    for attr in _TRANSIENT_FIELD_ATTRS:
        if attr in extension.__dict__:
            delattr(extension, attr)


# Modules dont les extensions peuvent s'appliquer : ceux que le chargeur importe (voir
# core/modules/__init__.py::load_modules). None tant que le chargement n'a pas commencé.
ALLOWED_MODULES: Optional[set] = None


def _refuse_unloaded_module(extension: type) -> None:
    """
    Un module que l'instance ne charge pas ne doit jamais modifier les modèles, même si son code
    est importé par erreur (un test, un script) : ses extensions s'appliqueraient alors à moitié,
    sans ses dépendances ni ses écrans.
    """
    if not extension.__module__.startswith("backend.app.modules."):
        return
    module = module_of(extension)
    if ALLOWED_MODULES is not None and module not in ALLOWED_MODULES:
        raise ModuleError(
            f"Module « {module} » : importé alors que l'instance ne le charge pas (absent de la liste "
            "« modules » d'instance.yaml) — ses extensions de modèles ne peuvent pas s'appliquer."
        )


class ModelExtension:
    """Classe de base d'une extension de modèle — voir la documentation du module."""

    def __init_subclass__(cls, **kwargs):
        if "__extends__" not in cls.__dict__:
            # Sous-classe d'une classe étendue (ModelExtension figure alors dans son MRO) : rien à
            # faire ici, on laisse la chaîne normale de __init_subclass__ suivre son cours.
            super().__init_subclass__(**kwargs)
            return
        target = cls.__dict__["__extends__"]
        if not isinstance(target, type):
            raise ModuleError(f"{cls.__name__} : __extends__ doit désigner une classe de modèle.")
        _refuse_unloaded_module(cls)
        apply_extension(target, cls)


def describe_extensions(target: type) -> list[str]:
    """Pour l'outil d'inspection : extensions appliquées à `target`, de la plus récente à la plus ancienne."""
    return [f"{module}.{ext.__name__}" for module, ext in reversed(APPLIED.get(target, []))]
