"""
Activation des modules base par base (lot 10 — specs/archive/plan_modularite.md § 4, architecture.md § 28.M).

Les modules sont chargés pour toute l'instance : mêmes classes, mêmes tables dans toutes les bases.
Une base peut cependant **désactiver** un module chargé. Il n'y a alors, dans cette base :

- ni ses menus, ni ses écrans, ni les champs qu'il ajoute aux écrans des autres (`/api/ui/menus`,
  `/api/ui/schema`) ;
- ni ses droits (synchronisés sans lui, `security.py`) ;
- ni ses rapports, ni ses actions ;
- ni son API : ses ressources, ses assistants et ses routes répondent par un refus (403) ;
- ni ses composants d'interface (`/api/ui/modules` ne l'annonce pas).

Ses tables et ses données restent : réactivé, il retrouve tout. Le réglage se fait depuis la console
d'administration, sans redémarrage : il est relu à chaque requête (une lecture d'`ir_modules`, une
seule fois par session).

Ses règles non plus ne s'appliquent pas aux modèles partagés (audit d'architecture, MOD-1) : ses
contrôles `@constrains` sont sautés (`CRUDMixin._run_constraints`), et ses surcharges de `create`,
`update`, `delete`, `copy` et `default_get` passent directement la main à la couche du dessous
(`extension._gate_by_activation`). Limite qui reste, inhérente au choix B du plan (§ 4) : les
autres méthodes qu'un module ajoute ou surcharge sur un modèle partagé (un calcul appelé par un
autre module, par exemple) restent celles du module chargé.

Règles : un module dont dépend un module actif ne se désactive pas ; un module ne s'active pas tant
qu'un module dont il dépend est inactif.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.i18n import _
from backend.app.core.modules.manifest import Manifest, ModuleError

_SESSION_KEY = "klepsydrix_inactive_modules"
CORE = "core"

NO_INACTIVE: frozenset = frozenset()


# --------------------------------------------------------------------------------------------
# Lecture de l'état
# --------------------------------------------------------------------------------------------

def read_inactive(connection) -> frozenset:
    """Modules chargés que cette base a désactivés."""
    from backend.app.core.modules import loaded_modules
    from backend.app.core.modules.state import ir_modules

    loaded = {manifest.name for manifest in loaded_modules()}
    rows = connection.execute(select(ir_modules.c.name).where(ir_modules.c.active.is_(False))).all()
    return frozenset(row.name for row in rows if row.name in loaded)


def inactive_modules(db: Optional[Session]) -> frozenset:
    """Modules désactivés dans la base de cette session — lus une fois par session (une requête)."""
    if db is None:
        return NO_INACTIVE
    cached = db.info.get(_SESSION_KEY)
    if cached is None:
        cached = read_inactive(db.connection())
        db.info[_SESSION_KEY] = cached
    return cached


def active_manifests(inactive: frozenset) -> list[Manifest]:
    from backend.app.core.modules import loaded_modules

    return [manifest for manifest in loaded_modules() if manifest.name not in inactive]


_OWNERS: Optional[dict] = None


def resource_owners() -> dict[str, str]:
    """{nom de ressource: module propriétaire} — calculé une fois, les modules étant figés."""
    global _OWNERS
    if _OWNERS is None:
        from backend.app.core.modules.security import model_owners

        _OWNERS = model_owners()
    return _OWNERS


def resource_owner(resource: str) -> str:
    return resource_owners().get(resource, CORE)


def is_resource_active(resource: str, inactive: frozenset) -> bool:
    return resource_owner(resource) not in inactive


def class_module(cls: type) -> str:
    """Module qui définit une classe — y compris une couche ajoutée par une extension."""
    return class_module_name(cls.__module__)


# --------------------------------------------------------------------------------------------
# Ce qu'un module inactif retire des réponses
# --------------------------------------------------------------------------------------------

def inactive_field_names(model: type, inactive: frozenset) -> set[str]:
    """Champs ajoutés à `model` par un module inactif, sous leurs noms publiés (colonnes et listes)."""
    if not inactive:
        return set()
    from backend.app.core.modules import _published
    from backend.app.core.modules.extension import _FIELD_OWNERS

    names = set()
    for name, owner in _FIELD_OWNERS.get(model, {}).items():
        if owner in inactive:
            names.add(name)
            names.add(_published(model, name))
    return names


def strip_inactive_fields(model: type, payload: dict, inactive: frozenset) -> dict:
    """Une écriture ne touche jamais un champ d'un module inactif (il garde sa valeur)."""
    names = inactive_field_names(model, inactive)
    return {key: value for key, value in payload.items() if key not in names} if names else payload


def active_attribute(model: type, name: str, inactive: frozenset, default=None):
    """
    Valeur de `name` sur `model`, sans les couches ajoutées par un module inactif : la définition
    suivante dans la chaîne des classes (celle du module du dessous) reprend sa place, comme si le
    module n'était pas là. Sert aux attributs déclaratifs (`__actions__`).
    """
    for cls in model.__mro__:
        if name in cls.__dict__ and class_module(cls) not in inactive:
            return cls.__dict__[name]
    return default


def filter_actions(actions: list, inactive: frozenset) -> list:
    """Retire les actions qui ouvrent un rapport ou un assistant d'un module inactif."""
    if not inactive:
        return actions
    from backend.app.core.reports import report_owner

    kept = []
    for action in actions:
        report = action.get("report") if isinstance(action, dict) else None
        if report and report_owner(report) in inactive:
            continue
        resource = action.get("resourceKey") if isinstance(action, dict) else None
        if resource and not is_resource_active(resource, inactive):
            continue
        kept.append(action)
    return kept


def filter_openapi(schema: dict, inactive: frozenset) -> dict:
    """
    Schéma de l'API sans ce qu'apportent les modules inactifs : routes et schémas de leurs
    ressources, champs qu'ils ajoutent aux autres, clés de paramètres qu'ils déclarent. Le schéma
    d'origine n'est jamais modifié.
    """
    if not inactive:
        return schema
    import copy

    from backend.app.core.api.generic import MODEL_MAP

    result = copy.deepcopy(schema)
    inactive_resources = {name for name in MODEL_MAP if not is_resource_active(name, inactive)}
    module_paths = module_route_paths()
    result["paths"] = {
        path: item for path, item in result.get("paths", {}).items()
        if _path_resource(path) not in inactive_resources and module_paths.get(path) not in inactive
    }
    schemas = result.get("components", {}).get("schemas", {})
    for schema_name in list(schemas):
        resource = _schema_resource(schema_name)
        if resource is None:
            continue
        if resource in inactive_resources:
            del schemas[schema_name]
            continue
        hidden = inactive_field_names(MODEL_MAP[resource], inactive)
        if not hidden:
            continue
        properties = schemas[schema_name].get("properties", {})
        for name in hidden:
            properties.pop(name, None)
        if "required" in schemas[schema_name]:
            schemas[schema_name]["required"] = [name for name in schemas[schema_name]["required"] if name not in hidden]
    _filter_setting_keys(schemas, inactive)
    return result


_SCHEMA_SUFFIXES = ("_ReadPayload", "_CreatePayload", "_UpdatePayload", "_ListResponse", "_ListRow")


def _schema_resource(schema_name: str) -> Optional[str]:
    from backend.app.core.api.generic import MODEL_MAP

    for suffix in _SCHEMA_SUFFIXES:
        if schema_name.endswith(suffix) and schema_name[: -len(suffix)] in MODEL_MAP:
            return schema_name[: -len(suffix)]
    return None


def _path_resource(path: str) -> Optional[str]:
    prefix = "/api/generic/"
    if not path.startswith(prefix):
        return None
    return path[len(prefix):].split("/", 1)[0]


def _filter_setting_keys(schemas: dict, inactive: frozenset) -> None:
    """Clés de paramètres système déclarées par un module inactif : retirées de l'énumération publiée."""
    from backend.app.core.models.system_setting import declared_settings

    hidden = {d.key for d in declared_settings() if class_module_name(d.module) in inactive}
    if not hidden:
        return
    enum_schema = schemas.get("SystemSettingKey")
    if enum_schema and "enum" in enum_schema:
        enum_schema["enum"] = [key for key in enum_schema["enum"] if key not in hidden]
    for schema_name in ("system_settings_ReadPayload", "system_settings_CreatePayload", "system_settings_UpdatePayload"):
        key_property = schemas.get(schema_name, {}).get("properties", {}).get("key")
        if key_property and isinstance(key_property.get("options"), list):
            key_property["options"] = [option for option in key_property["options"] if option.get("value") not in hidden]


def class_module_name(python_module: str) -> str:
    """Nom de module Skolastix d'un chemin Python (`backend.app.modules.<nom>.…`)."""
    parts = python_module.split(".")
    return parts[3] if parts[:3] == ["backend", "app", "modules"] and len(parts) > 3 else CORE


# --------------------------------------------------------------------------------------------
# Routes des modules
# --------------------------------------------------------------------------------------------

_MODULE_ROUTES: dict[str, str] = {}


def register_module_routes(module: str, router) -> None:
    """Retient les chemins des routes d'un module (pour retirer du schéma celles d'un module inactif)."""
    for route in router.routes:
        path = getattr(route, "path", None)
        if path:
            _MODULE_ROUTES[path] = module


def module_route_paths() -> dict[str, str]:
    return _MODULE_ROUTES


def refusal(module: str):
    from fastapi import HTTPException

    from backend.app.core.errors import MODULE_INACTIVE

    return HTTPException(status_code=403, detail={
        "code": MODULE_INACTIVE, "message": _("Le module « {module} » n'est pas activé dans cette base.", module=module),
    })


def module_guard(module: str):
    """Dépendance FastAPI des routes d'un module : refus si le module est inactif dans la base."""
    from fastapi import Depends

    from backend.app.core.database import get_db

    def guard(db: Session = Depends(get_db)) -> None:
        if module in inactive_modules(db):
            raise refusal(module)

    return guard


def resource_guard(resource: str):
    """Dépendance FastAPI des routes génériques d'une ressource : refus si son module est inactif."""
    from fastapi import Depends

    from backend.app.core.database import get_db

    owner = resource_owner(resource)

    def guard(db: Session = Depends(get_db)) -> None:
        if owner in inactive_modules(db):
            raise refusal(owner)

    return guard


# --------------------------------------------------------------------------------------------
# Changer l'état d'un module
# --------------------------------------------------------------------------------------------

def _dependency_closure(name: str, manifests: dict) -> set:
    seen, stack = set(), list(manifests[name].depends)
    while stack:
        current = stack.pop()
        if current in seen or current not in manifests:
            continue
        seen.add(current)
        stack.extend(manifests[current].depends)
    return seen


def check_change(name: str, active: bool, inactive: frozenset) -> None:
    """Refuse un changement qui laisserait un module actif sans un module dont il dépend."""
    from backend.app.core.modules import loaded_modules

    manifests = {m.name: m for m in loaded_modules()}
    if name not in manifests:
        raise ModuleError(_("Module « {module} » inconnu de cette instance.", module=name))
    if active:
        missing = sorted(d for d in _dependency_closure(name, manifests) if d in inactive)
        if missing:
            raise ModuleError(_(
                "Le module « {module} » dépend de modules inactifs : {missing}. Activez-les d'abord.",
                module=name, missing=", ".join(missing),
            ))
        return
    dependents = sorted(
        other for other in manifests
        if other != name and other not in inactive and name in _dependency_closure(other, manifests)
    )
    if dependents:
        raise ModuleError(_(
            "Le module « {module} » est nécessaire à des modules actifs : {dependents}. Désactivez-les d'abord.",
            module=name, dependents=", ".join(dependents),
        ))


def set_module_active(db: Session, name: str, active: bool) -> frozenset:
    """Active ou désactive un module dans la base de `db`, puis resynchronise ses droits. L'appelant valide."""
    from backend.app.core.modules.security import sync_rights
    from backend.app.core.modules.state import ir_modules

    inactive = read_inactive(db.connection())
    if (name not in inactive) == active:
        return inactive
    check_change(name, active, inactive)
    db.execute(ir_modules.update().where(ir_modules.c.name == name).values(active=active))
    updated = frozenset(inactive - {name}) if active else frozenset(inactive | {name})
    db.info[_SESSION_KEY] = updated
    sync_rights(db)
    return updated


def module_states(db: Session) -> list[dict]:
    """État de chaque module chargé dans la base de `db`, dans l'ordre de chargement."""
    from backend.app.core.modules import loaded_modules

    inactive = read_inactive(db.connection())
    manifests = {m.name: m for m in loaded_modules()}
    states = []
    for manifest in loaded_modules():
        dependents = sorted(
            other for other in manifests if other != manifest.name and manifest.name in _dependency_closure(other, manifests)
        )
        states.append({
            "name": manifest.name,
            "label": _(manifest.label) if manifest.label else manifest.name,
            "description": _(manifest.description) if manifest.description else "",
            "version": str(manifest.version),
            "active": manifest.name not in inactive,
            "depends": list(manifest.depends),
            "dependents": dependents,
        })
    return states
