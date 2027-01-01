"""
ODS (LibreOffice), par `odfpy`. Une cellule garde son type (nombre, date, booléen, texte). Les
répétitions de cellules et de lignes (`number-columns-repeated`, `number-rows-repeated`), par
lesquelles LibreOffice décrit les plages vides jusqu'au bout de la feuille, sont bornées : seules
comptent celles qui précèdent une valeur.
"""
from __future__ import annotations

import io
from datetime import date, datetime
from typing import Any, Optional

from backend.app.core.data_exchange.formats import DataExchangeFormatError, Table, check_archive, split_header
from backend.app.core.i18n import _

# Au-delà, une répétition ne peut décrire que du vide (une feuille LibreOffice compte 16 384
# colonnes et plus d'un million de lignes).
MAX_REPEAT = 1000


def _cell_value(cell) -> Any:
    from odf.namespaces import OFFICENS
    from odf.text import P

    value_type = cell.attributes.get((OFFICENS, "value-type"))
    if value_type in ("float", "percentage", "currency"):
        raw = cell.attributes.get((OFFICENS, "value"))
        number = float(raw)
        return int(number) if number.is_integer() else number
    if value_type == "date":
        raw = cell.attributes.get((OFFICENS, "date-value"))
        return datetime.fromisoformat(raw) if "T" in raw else date.fromisoformat(raw)
    if value_type == "boolean":
        return cell.attributes.get((OFFICENS, "boolean-value")) == "true"
    paragraphs = cell.getElementsByType(P)
    text = "\n".join(_text_of(paragraph) for paragraph in paragraphs)
    return text if text != "" else None


def _text_of(node) -> str:
    from odf.namespaces import TEXTNS

    parts = []
    for child in node.childNodes:
        if child.nodeType == child.TEXT_NODE:
            parts.append(child.data)
        elif child.qname == (TEXTNS, "s"):
            parts.append(" " * int(child.attributes.get((TEXTNS, "c"), 1)))
        elif child.qname == (TEXTNS, "tab"):
            parts.append("\t")
        else:
            parts.append(_text_of(child))
    return "".join(parts)


def read(content: bytes, sheet: Optional[str] = None) -> Table:
    from odf.namespaces import TABLENS
    from odf.opendocument import load
    from odf.table import CoveredTableCell, TableCell, TableRow
    from odf.table import Table as OdfTable

    check_archive(content)
    try:
        document = load(io.BytesIO(content))
    except Exception as error:  # noqa: BLE001 — odfpy lève des erreurs de natures diverses sur un fichier abîmé
        raise DataExchangeFormatError(_("Classeur LibreOffice illisible : {error}", error=error))
    tables = document.spreadsheet.getElementsByType(OdfTable)
    if not tables:
        raise DataExchangeFormatError(_("Le classeur ne contient aucune feuille."))
    if sheet:
        matching = [t for t in tables if t.attributes.get((TABLENS, "name")) == sheet]
        if not matching:
            raise DataExchangeFormatError(_("Feuille introuvable : {sheet}.", sheet=sheet))
        table = matching[0]
    else:
        table = tables[0]

    rows: list[list[Any]] = []
    pending_empty_rows = 0
    for row in table.getElementsByType(TableRow):
        values: list[Any] = []
        pending_empty_cells = 0
        for cell in row.childNodes:
            if cell.qname not in (TableCell().qname, CoveredTableCell().qname):
                continue
            repeat = int(cell.attributes.get((TABLENS, "number-columns-repeated"), 1))
            value = _cell_value(cell) if cell.qname == TableCell().qname else None
            if value is None:
                pending_empty_cells += min(repeat, MAX_REPEAT)
                continue
            values.extend([None] * pending_empty_cells)
            pending_empty_cells = 0
            values.extend([value] * min(repeat, MAX_REPEAT))
        repeat_rows = int(row.attributes.get((TABLENS, "number-rows-repeated"), 1))
        if not values:
            pending_empty_rows += min(repeat_rows, MAX_REPEAT)
            continue
        rows.extend([[] for _ in range(pending_empty_rows)])
        pending_empty_rows = 0
        rows.extend([list(values) for _ in range(min(repeat_rows, MAX_REPEAT))])
    return split_header(rows)


def write(header: list[str], rows: list[list[Any]]) -> bytes:
    from odf.opendocument import OpenDocumentSpreadsheet
    from odf.style import Style, TextProperties
    from odf.table import Table as OdfTable
    from odf.table import TableCell, TableRow
    from odf.text import P

    document = OpenDocumentSpreadsheet()
    bold = Style(name="EnTete", family="table-cell")
    bold.addElement(TextProperties(fontweight="bold"))
    document.automaticstyles.addElement(bold)
    table = OdfTable(name="Export")

    def cell_for(value: Any, style=None) -> TableCell:
        kwargs = {"stylename": style} if style is not None else {}
        if value is None:
            return TableCell(**kwargs)
        if isinstance(value, bool):
            cell = TableCell(valuetype="boolean", booleanvalue="true" if value else "false", **kwargs)
            cell.addElement(P(text=_("Oui") if value else _("Non")))
            return cell
        if isinstance(value, (int, float)):
            cell = TableCell(valuetype="float", value=value, **kwargs)
            cell.addElement(P(text=str(value)))
            return cell
        if isinstance(value, datetime):
            cell = TableCell(valuetype="date", datevalue=value.isoformat(timespec="seconds"), **kwargs)
            cell.addElement(P(text=value.isoformat(sep=" ", timespec="minutes")))
            return cell
        if isinstance(value, date):
            cell = TableCell(valuetype="date", datevalue=value.isoformat(), **kwargs)
            cell.addElement(P(text=value.isoformat()))
            return cell
        cell = TableCell(valuetype="string", **kwargs)  # texte : jamais une formule
        for line in str(value).split("\n"):
            cell.addElement(P(text=line))
        return cell

    header_row = TableRow()
    for value in header:
        header_row.addElement(cell_for(value, bold))
    table.addElement(header_row)
    for row in rows:
        table_row = TableRow()
        for value in row:
            table_row.addElement(cell_for(value))
        table.addElement(table_row)
    document.spreadsheet.addElement(table)
    buffer = io.BytesIO()
    document.write(buffer)
    return buffer.getvalue()
