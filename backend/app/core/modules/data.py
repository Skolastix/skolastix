"""
Données initiales d'un module (`data/*.json`) et jeu de démonstration (`demo/*.json`) — voir
specs/archive/plan_modularite.md § 5.12.

```json
{
  "model": "ref_regimes",
  "key": "code",
  "update": false,
  "records": [
    { "code": "DP", "name": "Demi-pensionnaire" },
    { "code": "DI", "name": "Interne", "parent_id": { "ref": "ref_regimes", "key": "DP" } }
  ]
}
```

- `key` : le champ qui identifie une ligne — il évite les doublons et permet à un autre fichier d'y
  faire référence (`{"ref": "<table>", "key": "<valeur>"}`, résolu par le `key` déclaré pour cette
  table). Une liste de champs fait une clé composée (`"key": ["name", "zip_code"]`, une ville),
  désignée alors par une liste de valeurs dans le même ordre ;
- une référence vers une table que les fichiers du module ne déclarent pas (la nomenclature d'un
  autre module) nomme la colonne qui la désigne : `{"ref": "ref_countries", "key": "FR", "field":
  "code"}` ;
- `"update": false` (par défaut) : lignes créées à l'installation du module, puis propriété de
  l'établissement, qui peut les modifier ou les supprimer ; `"update": true` : elles suivent le
  fichier à chaque nouvelle version du module (nomenclature nationale) ;
- fichiers chargés par ordre alphabétique, sauf qu'un fichier passe après ceux du module dont il
  désigne les lignes ; lignes dans l'ordre du fichier.

Écriture directe dans la table (comme le faisaient les insertions SQL de `init_db.py`) : certaines
nomenclatures refusent la création par l'API (ex. les sept jours de la grille horaire), et une donnée
livrée n'a pas d'auteur. Les valeurs par défaut des colonnes s'appliquent.
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.modules.manifest import Manifest, ModuleError


def _files(manifest: Manifest, folder: str) -> list[Path]:
    directory = manifest.path / folder
    return sorted(directory.glob("*.json")) if directory.is_dir() else []


def _table(name: str, where: str):
    from backend.app.core.models.base import Base

    table = Base.metadata.tables.get(name)
    if table is None:
        raise ModuleError(f"{where} : table inconnue « {name} ».")
    return table


def _key_columns(key) -> list[str]:
    return list(key) if isinstance(key, list) else [key]


def _references(value) -> set[str]:
    """Tables désignées par les références `{"ref": …}` d'une ligne de données."""
    if isinstance(value, dict) and "ref" in value and "key" in value:
        return {value["ref"]}
    if isinstance(value, dict):
        return set().union(*(_references(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(_references(v) for v in value)) if value else set()
    return set()


def _ordered(documents: list) -> list:
    """Ordre alphabétique, sauf qu'un fichier passe après ceux du module dont il désigne les lignes
    (une ville livrée désigne son département) ; une boucle de références est refusée."""
    declared = {document["model"] for _, document in documents}
    remaining, ordered = list(documents), []
    loaded: set[str] = set()
    while remaining:
        for index, (where, document) in enumerate(remaining):
            needs = (_references(document["records"]) & declared) - {document["model"]}
            if needs <= loaded:
                ordered.append(remaining.pop(index))
                loaded.add(document["model"])
                break
        else:
            raise ModuleError(f"{remaining[0][0]} : références circulaires entre fichiers de données.")
    return ordered


def _match(table, columns: list[str], values: list):
    return [table.c[column] == value for column, value in zip(columns, values)]


def load_data(db: Session, manifest: Manifest, *, folder: str = "data", only_updatable: bool = False) -> None:
    keys: dict[str, list[str]] = {}
    documents = []
    for path in _files(manifest, folder):
        where = f"Module « {manifest.name} », {folder}/{path.name}"
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ModuleError(f"{where} : JSON illisible ({error}).") from error
        for required in ("model", "key", "records"):
            if required not in document:
                raise ModuleError(f"{where} : clé « {required} » manquante.")
        keys.setdefault(document["model"], _key_columns(document["key"]))
        documents.append((where, document))

    for where, document in _ordered(documents):
        if only_updatable and not document.get("update", False):
            continue
        table = _table(document["model"], where)
        key = _key_columns(document["key"])
        for column in key:
            if column not in table.c:
                raise ModuleError(f"{where} : colonne clé « {column} » absente de {table.name}.")
        for record in document["records"]:
            values = {name: _resolve(db, value, keys, where) for name, value in record.items()}
            unknown = set(values) - set(table.c.keys())
            if unknown:
                raise ModuleError(f"{where} : colonne(s) inconnue(s) dans {table.name} : {', '.join(sorted(unknown))}.")
            if any(column not in values for column in key):
                raise ModuleError(f"{where} : une ligne n'a pas de valeur pour la clé « {', '.join(key)} ».")
            existing = db.execute(select(table.c.id).where(*_match(table, key, [values[c] for c in key]))).first()
            if existing is None:
                db.execute(table.insert().values(**values))
            elif document.get("update", False):
                db.execute(table.update().where(table.c.id == existing.id).values(**values))


def _resolve(db: Session, value, keys: dict, where: str):
    if not (isinstance(value, dict) and set(value) in ({"ref", "key"}, {"ref", "key", "field"})):
        return value
    table = _table(value["ref"], where)
    columns = _key_columns(value["field"]) if "field" in value else keys.get(value["ref"])
    if columns is None:
        raise ModuleError(f"{where} : référence vers {value['ref']}, dont aucun fichier de données ne déclare la clé "
                          f"(nommer la colonne : « field »).")
    wanted = _key_columns(value["key"]) if len(columns) > 1 else [value["key"]]
    if len(wanted) != len(columns) or any(column not in table.c for column in columns):
        raise ModuleError(f"{where} : référence {value['ref']}[{value['key']!r}] sans rapport avec la clé « {', '.join(columns)} ».")
    row = db.execute(select(table.c.id).where(*_match(table, columns, wanted))).first()
    if row is None:
        raise ModuleError(f"{where} : référence introuvable {value['ref']}[{', '.join(columns)}={value['key']!r}].")
    return row.id
