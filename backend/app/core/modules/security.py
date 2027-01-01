"""
Droits livrés par les modules (voir specs/archive/plan_modularite.md § 5.6, architecture.md § 28.C).

Chaque module peut fournir un `security.json` :

```json
{
  "groups":   [{ "name": "Gestionnaire STS", "implies": ["Consultation"] }],
  "access":   [{ "group": "Gestionnaire STS", "model": "wizard_sts_imports", "perms": "rwcu", "domain": null }],
  "override": [{ "group": "Consultation", "model": "students", "perms": "", "reason": "…" }]
}
```

Le calcul se fait **en mémoire, avant d'écrire en base** :

1. droits par défaut : tous les droits à Admin et à Gestionnaire, la lecture à Consultation, sur
   chaque objet de chaque module chargé (et du socle) — un module n'écrit donc que ses exceptions et
   ses groupes. Gestionnaire perd l'administration par les surcharges de `core/security.json` ;
2. le `security.json` du socle (`core/security.json` : objets sensibles fermés à Consultation…), puis
   celui de chaque module, dans l'ordre des dépendances : `access` ajoute une ligne, `override`
   remplace toutes les lignes déjà rassemblées pour ce couple groupe et modèle (`"perms": ""` les
   supprime) ;
3. le résultat remplace en base les lignes qui portent un `module` ; celles d'un administrateur
   (`module` vide, `is_system_generated` faux) ne sont jamais touchées.

La mise à jour se fait **en place** : une ligne qui existe déjà (même groupe, même modèle, même
module) garde son identifiant. C'est aussi ce qui reprend les bases d'avant les modules : leurs lignes
générées par l'application (`is_system_generated`, sans `module`) sont reconnues par leur groupe et leur
modèle, et reçoivent simplement leur `module`.

Un module retiré : le calcul est refait sans lui, et ses lignes disparaissent — la règle d'origine
qu'il avait remplacée revient d'elle-même. Ses groupes et leurs membres restent.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.modules.manifest import ModuleError

CORE = "core"
ADMIN = "Admin"
CONSULTATION = "Consultation"
# Tous les droits métier, sans l'administration : comptes et droits fermés, paramètres système en
# lecture seule (surcharges dans core/security.json). Le profil de la personne qui construit l'emploi
# du temps sans gérer les comptes, et celui du compte public d'une instance de démonstration
# (specs/architecture.md §27.I).
GESTIONNAIRE = "Gestionnaire"
# Groupes du socle donnant le droit d'exporter et d'importer des données (architecture.md § 29),
# en plus des droits sur le modèle. Déclarés dans core/security.json ; Admin les implique.
EXPORT_GROUP = "Export de données"
IMPORT_GROUP = "Import de données"
CORE_SECURITY_FILE = Path(__file__).resolve().parents[1] / "security.json"

# Objets du socle (plan § 6.2) : leurs droits par défaut appartiennent au socle, toujours chargé.
CORE_TABLES = {
    "users", "user_identity_providers", "password_reset_tokens", "res_groups", "ir_model_access",
    "custom_filters", "system_settings", "system_settings_form",
}

PERMS = ("read", "write", "create", "unlink")
_PERM_LETTERS = {"r": "read", "w": "write", "c": "create", "u": "unlink"}


@dataclass
class AccessRule:
    group: str
    model: str
    perms: frozenset
    domain: Optional[str]
    module: str


@dataclass
class GroupDef:
    name: str
    module: str
    implies: list = field(default_factory=list)


def _parse_perms(value: str, where: str) -> frozenset:
    unknown = set(value) - set(_PERM_LETTERS)
    if unknown:
        raise ModuleError(f"{where} : droits inconnus « {''.join(sorted(unknown))} » (lettres admises : r, w, c, u).")
    return frozenset(_PERM_LETTERS[letter] for letter in value)


def _domain_text(domain) -> Optional[str]:
    if domain is None:
        return None
    return domain if isinstance(domain, str) else json.dumps(domain)


def model_owners() -> dict[str, str]:
    """{nom de table: module propriétaire} pour toutes les ressources (tables et TransientModel)."""
    from backend.app.core.modules import all_models, loaded_modules

    owned_python_modules: dict[str, str] = {}
    for manifest in loaded_modules():
        prefix = f"backend.app.modules.{manifest.name}"
        for name, python_module in list(sys.modules.items()):
            if python_module is None or not (name == prefix or name.startswith(prefix + ".")):
                continue
            owned_python_modules.setdefault(name, manifest.name)
            for value in vars(python_module).values():
                if isinstance(value, type(sys)):
                    owned_python_modules.setdefault(value.__name__, manifest.name)
    owners = {}
    for tablename, model in all_models().items():
        if tablename in CORE_TABLES:
            owners[tablename] = CORE
        else:
            owners[tablename] = owned_python_modules.get(model.__module__, CORE)
    return owners


def _security_sources(inactive: frozenset = frozenset()) -> list[tuple[str, dict]]:
    from backend.app.core.modules import loaded_modules

    sources = [(CORE, json.loads(CORE_SECURITY_FILE.read_text(encoding="utf-8")))]
    for manifest in loaded_modules():
        if manifest.name in inactive:
            continue
        path = manifest.path / "security.json"
        if path.is_file():
            try:
                sources.append((manifest.name, json.loads(path.read_text(encoding="utf-8"))))
            except ValueError as error:
                raise ModuleError(f"Module « {manifest.name} » : security.json illisible ({error}).") from error
    return sources


def _depends_on(module: str, other: str) -> bool:
    """`module` dépend-il (directement ou non) de `other` ? Le socle est sous tous les modules."""
    from backend.app.core.modules import loaded_modules

    if other == CORE:
        return True
    manifests = {m.name: m for m in loaded_modules()}
    stack, seen = [module], set()
    while stack:
        current = stack.pop()
        if current in seen or current not in manifests:
            continue
        seen.add(current)
        for dependency in manifests[current].depends:
            if dependency == other:
                return True
            stack.append(dependency)
    return False


def compute_rights(only_groups: Optional[set] = None, inactive: frozenset = frozenset()) -> tuple[list[GroupDef], list[AccessRule]]:
    """
    Groupes et lignes de droits voulus, dans l'ordre d'écriture. `inactive` : modules désactivés
    dans la base (lot 10, voir activation.py) — ni droits par défaut sur leurs objets, ni règles
    de leur `security.json` ; un `override` qu'ils posaient disparaît, et la règle d'origine revient.
    """
    owners = model_owners()
    tables = sorted(table for table in owners if owners[table] not in inactive)
    groups: dict[str, GroupDef] = {
        ADMIN: GroupDef(ADMIN, CORE), CONSULTATION: GroupDef(CONSULTATION, CORE), GESTIONNAIRE: GroupDef(GESTIONNAIRE, CORE),
    }
    rules: list[AccessRule] = [
        AccessRule(ADMIN, table, frozenset(PERMS), None, owners[table]) for table in tables
    ] + [
        AccessRule(CONSULTATION, table, frozenset({"read"}), None, owners[table]) for table in tables
    ] + [
        AccessRule(GESTIONNAIRE, table, frozenset(PERMS), None, owners[table]) for table in tables
    ]
    overridden_by: dict[tuple[str, str], str] = {}

    for module, data in _security_sources(inactive):
        where = "Socle (core/security.json)" if module == CORE else f"Module « {module} » (security.json)"
        unknown = set(data) - {"groups", "access", "override"}
        if unknown:
            raise ModuleError(f"{where} : clé(s) inconnue(s) : {', '.join(sorted(unknown))}.")
        for group in data.get("groups", []):
            name = group["name"]
            if name in groups:
                raise ModuleError(f"{where} : le groupe « {name} » est déjà déclaré par « {groups[name].module} ».")
            groups[name] = GroupDef(name, module, list(group.get("implies", [])))
        for entry in data.get("access", []):
            _check_target(entry, groups, owners, where)
            rules.append(AccessRule(entry["group"], entry["model"], _parse_perms(entry.get("perms", "r"), where),
                                    _domain_text(entry.get("domain")), module))
        for entry in data.get("override", []):
            _check_target(entry, groups, owners, where)
            key = (entry["group"], entry["model"])
            if entry["group"] == ADMIN:
                raise ModuleError(f"{where} : le groupe Admin ne peut pas être restreint ({entry['model']}).")
            if not entry.get("reason"):
                raise ModuleError(f"{where} : override de {key} sans motif (« reason » obligatoire).")
            previous = overridden_by.get(key)
            if previous and not _depends_on(module, previous):
                raise ModuleError(
                    f"{where} : « {previous} » remplace déjà la règle {key}, et les deux modules ne dépendent pas l'un de l'autre."
                )
            overridden_by[key] = module
            positions = [i for i, r in enumerate(rules) if (r.group, r.model) == key]
            if not positions:
                raise ModuleError(f"{where} : aucune règle à remplacer pour {key}.")
            perms = _parse_perms(entry.get("perms", ""), where)
            replacement = [AccessRule(key[0], key[1], perms, _domain_text(entry.get("domain")), module)] if perms else []
            first = positions[0]
            rules = [r for i, r in enumerate(rules) if i not in positions]
            rules[first:first] = replacement

    # Admin et Gestionnaire impliquent les groupes fonctionnels du socle (export, import) : ils ont
    # tous les droits métier, sans qu'on doive les ajouter à chacun.
    for holder in (ADMIN, GESTIONNAIRE):
        for name in (EXPORT_GROUP, IMPORT_GROUP):
            if name in groups and name not in groups[holder].implies:
                groups[holder].implies.append(name)
    for group in groups.values():
        for implied in group.implies:
            if implied not in groups:
                raise ModuleError(f"Groupe « {group.name} » (module « {group.module} ») : groupe impliqué « {implied} » inconnu.")
    if only_groups is not None:
        groups = {name: g for name, g in groups.items() if name in only_groups}
        rules = [r for r in rules if r.group in only_groups]
    return list(groups.values()), rules


def _check_target(entry: dict, groups: dict, owners: dict, where: str) -> None:
    if entry.get("group") not in groups:
        raise ModuleError(f"{where} : groupe inconnu « {entry.get('group')} ».")
    if entry.get("model") not in owners:
        raise ModuleError(f"{where} : objet inconnu « {entry.get('model')} ».")


def sync_rights(db: Session, only_groups: Optional[set] = None) -> None:
    """Écrit en base les groupes et droits calculés par compute_rights() (voir la documentation du module)."""
    from backend.app.core.models.access import IrModelAccess, ResGroup, res_group_implied
    from backend.app.core.models.base import execute_dml, sql_table
    from backend.app.core.modules.activation import read_inactive

    groups, rules = compute_rights(only_groups, read_inactive(db.connection()))
    group_table = sql_table(ResGroup.__table__)
    access_table = sql_table(IrModelAccess.__table__)

    group_ids: dict[str, int] = {}
    existing_groups = {row.name: row for row in db.execute(select(group_table.c.id, group_table.c.name, group_table.c.module))}
    for group in groups:
        row = existing_groups.get(group.name)
        if row is None:
            result = execute_dml(db, group_table.insert().values(name=group.name, is_system_generated=True, module=group.module))
            primary_key = result.inserted_primary_key
            assert primary_key is not None  # INSERT d'une seule ligne, dans une table à clé primaire
            group_ids[group.name] = primary_key[0]
        else:
            if row.module != group.module:
                db.execute(group_table.update().where(group_table.c.id == row.id).values(module=group.module, is_system_generated=True))
            group_ids[group.name] = row.id
    for group in groups:
        for implied in group.implies:
            if implied not in group_ids:
                continue  # groupe impliqué hors de la synchronisation partielle (only_groups)
            present = db.execute(select(res_group_implied).where(
                res_group_implied.c.group_id == group_ids[group.name],
                res_group_implied.c.implied_group_id == group_ids[implied],
            )).first()
            if present is None:
                db.execute(res_group_implied.insert().values(group_id=group_ids[group.name], implied_group_id=group_ids[implied]))

    managed_group_ids = set(group_ids.values()) if only_groups is not None else None
    query = select(access_table).where(
        (access_table.c.module.is_not(None)) | (access_table.c.is_system_generated.is_(True))
    )
    existing = [row for row in db.execute(query) if managed_group_ids is None or row.group_id in managed_group_ids]
    # Rapprochement d'une règle voulue avec une ligne existante, par ordre de préférence : même
    # groupe, modèle ET module ; puis ligne générée d'avant les modules (sans module) ; puis ligne
    # d'un autre module pour le même groupe et le même modèle (objet passé d'un module à un autre,
    # lors d'une extraction). Dans tous les cas la ligne garde son identifiant.
    by_exact: dict = {}
    by_legacy: dict = {}
    by_pair: dict = {}
    for row in existing:
        if row.module is not None:
            by_exact.setdefault((row.group_id, row.model, row.module), []).append(row)
        else:
            by_legacy.setdefault((row.group_id, row.model), []).append(row)
        by_pair.setdefault((row.group_id, row.model), []).append(row)

    kept: set = set()

    def take(candidates):
        for row in candidates or []:
            if row.id not in kept:
                kept.add(row.id)
                return row
        return None

    for rule in rules:
        values = {
            "model": rule.model,
            "group_id": group_ids[rule.group],
            "perm_read": "read" in rule.perms,
            "perm_write": "write" in rule.perms,
            "perm_create": "create" in rule.perms,
            "perm_unlink": "unlink" in rule.perms,
            "domain": rule.domain,
            "is_system_generated": True,
            "module": rule.module,
        }
        pair = (values["group_id"], rule.model)
        row = take(by_exact.get(pair + (rule.module,))) or take(by_legacy.get(pair)) or take(by_pair.get(pair))
        if row is None:
            db.execute(access_table.insert().values(**values))
            continue
        current = {key: getattr(row, key) for key in values}
        if current != values:
            db.execute(access_table.update().where(access_table.c.id == row.id).values(**values))
    obsolete = [row.id for row in existing if row.id not in kept]
    if obsolete:
        db.execute(access_table.delete().where(access_table.c.id.in_(obsolete)))
