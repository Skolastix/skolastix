"""
CSV : séparateur détecté (`;`, `,` ou tabulation), encodage UTF-8 (avec ou sans BOM), repli sur
Windows-1252 pour un fichier enregistré par un Excel français. À l'écriture : UTF-8 avec BOM et
point-virgule, pour qu'Excel l'ouvre correctement en français.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from typing import Any, Optional

from backend.app.core.data_exchange.formats import DataExchangeFormatError, Table, needs_neutralizing, split_header
from backend.app.core.i18n import _

DELIMITERS = (";", ",", "\t")


def decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DataExchangeFormatError(_("Encodage du fichier non reconnu (UTF-8 ou Windows-1252 attendu)."))


def detect_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(sample, delimiters="".join(DELIMITERS)).delimiter
    except csv.Error:
        first_line = text.splitlines()[0] if text.splitlines() else ""
        return max(DELIMITERS, key=first_line.count)


def read_text(text: str, delimiter: Optional[str] = None) -> Table:
    if not text.strip():
        raise DataExchangeFormatError(_("Le fichier ne contient aucune ligne."))
    delimiter = delimiter or detect_delimiter(text)
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error as error:
        raise DataExchangeFormatError(_("Fichier CSV illisible : {error}", error=error))
    return split_header(rows)


def read(content: bytes, sheet: Optional[str] = None) -> Table:
    return read_text(decode(content))


def cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return _("Oui") if value else _("Non")
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return repr(value).replace(".", ",") if value != int(value) else str(int(value))
    text = str(value)
    return "'" + text if needs_neutralizing(text) else text


def write_text(header: list[str], rows: list[list[Any]], delimiter: str) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow([cell_text(value) for value in header])
    for row in rows:
        writer.writerow([cell_text(value) for value in row])
    return buffer.getvalue()


def write(header: list[str], rows: list[list[Any]]) -> bytes:
    return write_text(header, rows, ";").encode("utf-8-sig")
