"""
Identifiants externes (colonne `external_id` de chaque table, voir `Base.external_id` et
architecture.md § 29.H).

- `backfill_external_ids` : renseigne les identifiants manquants — lignes insérées en SQL brut
  (jeu de démonstration, anciennes bases à qui la colonne vient d'être ajoutée). Appelé après chaque
  mise à niveau de base et à la fin du jeu de démonstration ; une table déjà à jour ne coûte qu'une
  requête.
- `ensure_external_ids` : même chose pour quelques lignes précises, juste avant un export compatible
  import (filet de sécurité : une ligne insérée en SQL brut depuis le dernier balayage).
- `find_by_external_id` : l'enregistrement désigné par un identifiant, dans la table d'un modèle.

Les écritures passent par des requêtes SQL directes (pas par l'ORM) : attribuer un identifiant n'est
pas une modification de l'enregistrement — ni sa date de modification, ni son auteur ne changent, et
le mode exclusif (qui contrôle les objets de l'ORM au moment du flush) ne s'en mêle pas.
"""
from __future__ import annotations

import secrets
from typing import Iterable, Optional

from sqlalchemy import inspect, select

from backend.app.core.models.base import AUTO_EXTERNAL_ID_PREFIX, EXTERNAL_ID_COLUMN

BATCH = 1000


def new_external_id(table_name: str) -> str:
    return f"{AUTO_EXTERNAL_ID_PREFIX}{table_name}_{secrets.token_hex(6)}"


def _tables_with_external_id(connection):
    from backend.app.core.models.base import Base

    present = set(inspect(connection).get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name in present and EXTERNAL_ID_COLUMN in table.c and "id" in table.c:
            yield table


def _random_suffix(dialect: str):
    """Douze caractères hexadécimaux aléatoires, tirés PAR LIGNE par le moteur lui-même."""
    from sqlalchemy import String, cast, func

    if dialect == "sqlite":
        return func.lower(func.hex(func.randomblob(6)))
    if dialect == "postgresql":
        return func.substr(func.md5(cast(func.random(), String)), 1, 12)
    return None


def backfill_external_ids(connection) -> int:
    """
    Attribue un identifiant aux lignes qui n'en ont pas, dans toutes les tables. Renvoie leur nombre.
    Une requête par table (suffixe aléatoire tiré par le moteur pour chaque ligne) : une base de
    démonstration compte des dizaines de milliers de lignes, une requête par ligne prendrait des
    minutes. Repli ligne par ligne pour un autre moteur.
    """
    from sqlalchemy import literal

    total = 0
    suffix = _random_suffix(connection.dialect.name)
    for table in _tables_with_external_id(connection):
        column = table.c[EXTERNAL_ID_COLUMN]
        if suffix is not None:
            result = connection.execute(
                table.update().where(column.is_(None))
                .values({column: literal(f"{AUTO_EXTERNAL_ID_PREFIX}{table.name}_") + suffix})
            )
            total += result.rowcount or 0
            continue
        while True:
            ids = connection.execute(select(table.c.id).where(column.is_(None)).limit(BATCH)).scalars().all()
            if not ids:
                break
            for record_id in ids:
                connection.execute(table.update().where(table.c.id == record_id).values({column: new_external_id(table.name)}))
            total += len(ids)
    return total


def ensure_external_ids(db, model, ids: Iterable[int]) -> None:
    """Attribue un identifiant aux lignes `ids` de `model` qui n'en ont pas encore."""
    table = model.__table__
    column = table.c[EXTERNAL_ID_COLUMN]
    ids = [i for i in dict.fromkeys(ids) if i is not None]
    if not ids:
        return
    missing = db.execute(select(table.c.id).where(table.c.id.in_(ids), column.is_(None))).scalars().all()
    for record_id in missing:
        db.execute(table.update().where(table.c.id == record_id).values({column: new_external_id(table.name)}))


def find_by_external_id(db, model, value: str) -> Optional[int]:
    """
    Identifiant (clé primaire) de l'enregistrement de `model` qui porte l'identifiant externe
    `value`, lu sans filtre de lecture ; None s'il n'existe pas. L'appelant décide quoi faire d'un
    enregistrement existant que l'utilisateur ne peut pas lire.
    """
    table = model.__table__
    return db.execute(select(table.c.id).where(table.c[EXTERNAL_ID_COLUMN] == value)).scalar()
