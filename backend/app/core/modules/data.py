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
  table) ;
- `"update": false` (par défaut) : lignes créées à l'installation du module, puis propriété de
  l'établissement, qui peut les modifier ou les supprimer ; `"update": true` : elles suivent le
  fichier à chaque nouvelle version du module (nomenclature nationale) ;
- fichiers chargés par ordre alphabétique, lignes dans l'ordre du fichier.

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


def load_data(db: Session, manifest: Manifest, *, folder: str = "data", only_updatable: bool = False) -> None:
    keys: dict[str, str] = {}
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
        keys.setdefault(document["model"], document["key"])
        documents.append((where, document))

    for where, document in documents:
        if only_updatable and not document.get("update", False):
            continue
        table = _table(document["model"], where)
        key = document["key"]
        if key not in table.c:
            raise ModuleError(f"{where} : colonne clé « {key} » absente de {table.name}.")
        for record in document["records"]:
            values = {name: _resolve(db, value, keys, where) for name, value in record.items()}
            unknown = set(values) - set(table.c.keys())
            if unknown:
                raise ModuleError(f"{where} : colonne(s) inconnue(s) dans {table.name} : {', '.join(sorted(unknown))}.")
            if key not in values:
                raise ModuleError(f"{where} : une ligne n'a pas de valeur pour la clé « {key} ».")
            existing = db.execute(select(table.c.id).where(table.c[key] == values[key])).first()
            if existing is None:
                db.execute(table.insert().values(**values))
            elif document.get("update", False):
                db.execute(table.update().where(table.c.id == existing.id).values(**values))


def _resolve(db: Session, value, keys: dict, where: str):
    if not (isinstance(value, dict) and set(value) == {"ref", "key"}):
        return value
    table = _table(value["ref"], where)
    key = keys.get(value["ref"])
    if key is None:
        raise ModuleError(f"{where} : référence vers {value['ref']}, dont aucun fichier de données ne déclare la clé.")
    row = db.execute(select(table.c.id).where(table.c[key] == value["key"])).first()
    if row is None:
        raise ModuleError(f"{where} : référence introuvable {value['ref']}[{key}={value['key']!r}].")
    return row.id
