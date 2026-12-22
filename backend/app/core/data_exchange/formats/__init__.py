"""
Lecteurs et écrivains de fichiers tabulaires, **purs** : ni base, ni modèle, ni session — même patron
que les parseurs des formats tiers (architecture.md § 15.AB). Un lecteur prend un contenu et renvoie
un en-tête et des lignes ; un écrivain fait l'inverse. Toute erreur de lecture lève
`DataExchangeFormatError`, dont le message est affichable tel quel à l'utilisateur.

Formats : CSV, XLSX (Excel), ODS (LibreOffice), et TSV — le texte séparé par des tabulations que
produisent et lisent le presse-papiers et les tableurs (Ctrl+C / Ctrl+V).

Les valeurs écrites sont des types Python simples (`str`, `int`, `float`, `bool`, `date`,
`datetime`, `None`) : les classeurs les gardent typées, le CSV et le TSV les écrivent en texte. Les
valeurs lues sont celles du fichier : du texte pour CSV et TSV, des valeurs typées pour XLSX et ODS
quand la cellule l'est.

**Injection de formules.** Une cellule de texte qui commence par `=`, `+`, `-` ou `@` serait
exécutée par un tableur. Chaque écrivain la neutralise à sa façon : apostrophe en tête pour CSV et
TSV (convention des tableurs, invisible à l'affichage), cellule forcée en texte pour XLSX ; une
cellule ODS de type texte n'est jamais une formule. À la lecture, l'apostrophe ajoutée est retirée.
"""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from typing import Any, Optional

from backend.app.core.i18n import _


class DataExchangeFormatError(ValueError):
    """Fichier illisible, ou trop gros : message affichable à l'utilisateur."""


@dataclass
class Table:
    header: list[str]
    rows: list[list[Any]] = field(default_factory=list)


FORMULA_PREFIXES = ("=", "+", "-", "@")

# Plafonds de lecture d'une archive (XLSX et ODS sont des fichiers ZIP) : taille décompressée, et
# rapport de compression au-delà duquel le fichier est une « bombe ZIP » plutôt qu'un classeur.
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200

FORMATS = {
    "csv": {"extension": "csv", "mime_type": "text/csv; charset=utf-8"},
    "xlsx": {"extension": "xlsx", "mime_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    "ods": {"extension": "ods", "mime_type": "application/vnd.oasis.opendocument.spreadsheet"},
    "tsv": {"extension": "tsv", "mime_type": "text/tab-separated-values; charset=utf-8"},
}


def needs_neutralizing(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(FORMULA_PREFIXES)


def unneutralize(value: Any) -> Any:
    """Retire l'apostrophe qu'un export a placée devant une valeur qui ressemble à une formule."""
    if isinstance(value, str) and len(value) > 1 and value[0] == "'" and value[1] in FORMULA_PREFIXES:
        return value[1:]
    return value


def format_from_filename(filename: Optional[str]) -> Optional[str]:
    if not filename or "." not in filename:
        return None
    extension = filename.rsplit(".", 1)[1].lower()
    if extension == "txt":
        return "tsv"
    return extension if extension in FORMATS else None


def check_archive(content: bytes) -> None:
    """Refuse une archive ZIP illisible, trop grosse une fois décompressée, ou anormalement compressée."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        raise DataExchangeFormatError(_("Le fichier n'est pas un classeur valide (archive illisible)."))
    total = sum(info.file_size for info in archive.infolist())
    compressed = sum(info.compress_size for info in archive.infolist()) or 1
    if total > MAX_UNCOMPRESSED_BYTES or total / compressed > MAX_COMPRESSION_RATIO:
        raise DataExchangeFormatError(_("Le classeur est trop volumineux une fois décompressé."))


def read(fmt: str, content: bytes, *, sheet: Optional[str] = None) -> Table:
    """Lit `content` au format `fmt` ; la première ligne non vide est l'en-tête."""
    reader = _module(fmt)
    table = reader.read(content, sheet=sheet)
    return _clean(table)


def write(fmt: str, header: list[str], rows: list[list[Any]]) -> bytes:
    return _module(fmt).write(header, rows)


def _module(fmt: str):
    from backend.app.core.data_exchange.formats import csv_format, ods_format, tsv_format, xlsx_format

    modules = {"csv": csv_format, "xlsx": xlsx_format, "ods": ods_format, "tsv": tsv_format}
    if fmt not in modules:
        raise DataExchangeFormatError(_("Format de fichier non pris en charge : {fmt}.", fmt=fmt))
    return modules[fmt]


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _clean(table: Table) -> Table:
    """En-têtes en texte nettoyé, lignes vides retirées, cellules au nombre des colonnes."""
    rows = [row for row in table.rows if not all(_is_empty(value) for value in row)]
    header = ["" if value is None else str(value).strip() for value in table.header]
    while header and header[-1] == "":
        header.pop()
    width = len(header)
    cleaned = []
    for row in rows:
        row = [unneutralize(value) for value in row[:width]]
        cleaned.append(row + [None] * (width - len(row)))
    return Table(header=header, rows=cleaned)


def split_header(rows: list[list[Any]]) -> Table:
    """Première ligne non vide = en-tête, le reste = lignes (commun aux lecteurs)."""
    for index, row in enumerate(rows):
        if not all(_is_empty(value) for value in row):
            return Table(header=list(row), rows=[list(r) for r in rows[index + 1:]])
    raise DataExchangeFormatError(_("Le fichier ne contient aucune ligne."))
