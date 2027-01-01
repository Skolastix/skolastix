"""
XLSX (Excel), par `openpyxl`. Lecture en mode `read_only` (le classeur n'est pas chargé en entier) et
`data_only` (la valeur calculée d'une formule, jamais la formule elle-même). Première feuille, sauf si
une autre est désignée.
"""
from __future__ import annotations

import io
from typing import Any, Optional

from backend.app.core.data_exchange.formats import (
    DataExchangeFormatError,
    Table,
    check_archive,
    needs_neutralizing,
    split_header,
)
from backend.app.core.i18n import _


def read(content: bytes, sheet: Optional[str] = None) -> Table:
    from openpyxl import load_workbook

    check_archive(content)
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as error:  # noqa: BLE001 — openpyxl lève des erreurs de natures diverses sur un fichier abîmé
        raise DataExchangeFormatError(_("Classeur Excel illisible : {error}", error=error))
    try:
        if sheet:
            if sheet not in workbook.sheetnames:
                raise DataExchangeFormatError(_("Feuille introuvable : {sheet}.", sheet=sheet))
            worksheet = workbook[sheet]
        else:
            worksheet = workbook.worksheets[0]
        rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
    finally:
        workbook.close()
    return split_header(rows)


def write(header: list[str], rows: list[list[Any]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font

    workbook = Workbook(write_only=True)
    worksheet = workbook.create_sheet()
    bold = Font(bold=True)
    header_cells = []
    for value in header:
        cell = WriteOnlyCell(worksheet, value=value)
        cell.font = bold
        header_cells.append(cell)
    worksheet.append(header_cells)
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(worksheet, value=value)
            if needs_neutralizing(value):
                cell.data_type = "s"  # texte, jamais une formule
            cells.append(cell)
        worksheet.append(cells)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
