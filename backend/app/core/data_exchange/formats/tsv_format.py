"""
TSV : texte séparé par des tabulations, tel que le presse-papiers des tableurs le produit et le lit
(Ctrl+C / Ctrl+V). Une cellule qui contient une tabulation, un retour à la ligne ou un guillemet est
entourée de guillemets, guillemets internes doublés — comme Excel et LibreOffice.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.app.core.data_exchange.formats import Table
from backend.app.core.data_exchange.formats.csv_format import decode, read_text, write_text


def read(content: bytes, sheet: Optional[str] = None) -> Table:
    return read_text(decode(content), delimiter="\t")


def write(header: list[str], rows: list[list[Any]]) -> bytes:
    return write_text(header, rows, "\t").encode("utf-8")
