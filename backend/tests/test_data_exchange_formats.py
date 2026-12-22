"""
Lecteurs et écrivains de fichiers tabulaires (core/data_exchange/formats/) — purs, sans base : voir
architecture.md § 29.
"""
import io
import zipfile
from datetime import date, datetime

import pytest

from backend.app.core.data_exchange import formats
from backend.app.core.data_exchange.formats import DataExchangeFormatError

HEADER = ["Nom", "Date", "Nombre", "Actif", "Vide"]
ROWS = [["Ada", date(2026, 1, 2), 3.5, True, None], ["Bob", None, 2, False, None]]


class TestRoundTrip:
    @pytest.mark.parametrize("fmt", ["csv", "tsv", "xlsx", "ods"])
    def test_header_and_values_survive_a_round_trip(self, fmt):
        table = formats.read(fmt, formats.write(fmt, HEADER, ROWS))
        assert table.header == HEADER
        assert [row[0] for row in table.rows] == ["Ada", "Bob"]
        assert len(table.rows) == 2 and all(len(row) == len(HEADER) for row in table.rows)

    def test_spreadsheets_keep_types(self):
        for fmt in ("xlsx", "ods"):
            row = formats.read(fmt, formats.write(fmt, HEADER, ROWS)).rows[0]
            assert row[1] in (date(2026, 1, 2), datetime(2026, 1, 2))
            assert row[2] == 3.5
            assert row[3] is True
            assert row[4] is None

    def test_csv_writes_text_the_french_way(self):
        text = formats.write("csv", HEADER, ROWS).decode("utf-8-sig")
        first = text.splitlines()[1]
        assert first == "Ada;2026-01-02;3,5;Oui;"
        assert formats.write("csv", HEADER, ROWS).startswith(b"\xef\xbb\xbf")  # BOM : Excel lit l'UTF-8


class TestCsvReading:
    @pytest.mark.parametrize("delimiter", [";", ",", "\t"])
    def test_delimiter_is_detected(self, delimiter):
        content = f"Nom{delimiter}Prénom\nMartin{delimiter}Léa\n".encode("utf-8")
        table = formats.read("csv", content)
        assert table.header == ["Nom", "Prénom"]
        assert table.rows == [["Martin", "Léa"]]

    def test_windows_1252_file_from_a_french_excel(self):
        table = formats.read("csv", "Nom;Ville\nÉlodie;Orléans\n".encode("cp1252"))
        assert table.rows == [["Élodie", "Orléans"]]

    def test_quoted_cells_with_separators_quotes_and_newlines(self):
        content = 'Nom;Note\n"Martin; Léa";"Dit ""bonjour""\nsur deux lignes"\n'.encode("utf-8")
        assert formats.read("csv", content).rows == [["Martin; Léa", 'Dit "bonjour"\nsur deux lignes']]

    def test_leading_empty_lines_trailing_empty_rows_and_short_rows(self):
        content = "\n\nNom;Prénom;Âge\nMartin\n;;\n\n".encode("utf-8")
        table = formats.read("csv", content)
        assert table.header == ["Nom", "Prénom", "Âge"]
        assert table.rows == [["Martin", None, None]]

    def test_empty_file_is_refused_with_a_readable_message(self):
        with pytest.raises(DataExchangeFormatError, match="aucune ligne"):
            formats.read("csv", b"   \n")


class TestFormulaNeutralization:
    def test_csv_and_tsv_prefix_formulas_and_reading_removes_the_prefix(self):
        for fmt in ("csv", "tsv"):
            content = formats.write(fmt, ["Valeur"], [["=1+1"], ["+33 6"], ["@cmd"], ["-x"], ["normal"]])
            assert "'=1+1" in content.decode("utf-8-sig")
            assert [row[0] for row in formats.read(fmt, content).rows] == ["=1+1", "+33 6", "@cmd", "-x", "normal"]

    def test_xlsx_stores_a_formula_like_value_as_text(self):
        from openpyxl import load_workbook

        content = formats.write("xlsx", ["Valeur"], [["=SOMME(A1:A2)"]])
        sheet = load_workbook(io.BytesIO(content)).worksheets[0]
        assert sheet["A2"].data_type == "s"
        assert sheet["A2"].value == "=SOMME(A1:A2)"

    def test_ods_text_cells_are_never_formulas(self):
        content = formats.write("ods", ["Valeur"], [["=1+1"]])
        assert b"table:formula" not in zipfile.ZipFile(io.BytesIO(content)).read("content.xml")


class TestSpreadsheets:
    def test_xlsx_designated_sheet_and_missing_sheet(self):
        from openpyxl import Workbook

        workbook = Workbook()
        workbook.active.title = "Notes"
        workbook.active.append(["A"])
        other = workbook.create_sheet("Élèves")
        other.append(["Nom"])
        other.append(["Martin"])
        buffer = io.BytesIO()
        workbook.save(buffer)
        assert formats.read("xlsx", buffer.getvalue(), sheet="Élèves").rows == [["Martin"]]
        with pytest.raises(DataExchangeFormatError, match="Feuille introuvable"):
            formats.read("xlsx", buffer.getvalue(), sheet="Absente")

    def test_ods_repeated_cells_and_rows_are_expanded_and_bounded(self):
        from odf.opendocument import OpenDocumentSpreadsheet
        from odf.table import Table, TableCell, TableRow
        from odf.text import P

        document = OpenDocumentSpreadsheet()
        table = Table(name="Feuille")
        header = TableRow()
        for title in ("A", "B", "C"):
            cell = TableCell(valuetype="string")
            cell.addElement(P(text=title))
            header.addElement(cell)
        header.addElement(TableCell(numbercolumnsrepeated=16000))  # vide jusqu'au bout de la feuille
        table.addElement(header)
        row = TableRow(numberrowsrepeated=2)
        cell = TableCell(valuetype="float", value=7, numbercolumnsrepeated=2)
        cell.addElement(P(text="7"))
        row.addElement(cell)
        row.addElement(TableCell(numbercolumnsrepeated=16000))
        table.addElement(row)
        table.addElement(TableRow(numberrowsrepeated=1000000))  # vide jusqu'en bas
        document.spreadsheet.addElement(table)
        buffer = io.BytesIO()
        document.write(buffer)
        parsed = formats.read("ods", buffer.getvalue())
        assert parsed.header == ["A", "B", "C"]
        assert parsed.rows == [[7, 7, None], [7, 7, None]]

    @pytest.mark.parametrize("fmt", ["xlsx", "ods"])
    def test_corrupted_file_is_refused_with_a_readable_message(self, fmt):
        with pytest.raises(DataExchangeFormatError):
            formats.read(fmt, b"ceci n'est pas un classeur")

    def test_archive_too_big_once_uncompressed_is_refused(self, monkeypatch):
        content = formats.write("xlsx", HEADER, ROWS)
        monkeypatch.setattr(formats, "MAX_UNCOMPRESSED_BYTES", 1000)
        with pytest.raises(DataExchangeFormatError, match="trop volumineux"):
            formats.read("xlsx", content)

    def test_zip_bomb_is_refused_by_its_compression_ratio(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("content.xml", b"0" * (20 * 1024 * 1024))
        with pytest.raises(DataExchangeFormatError, match="trop volumineux"):
            formats.read("ods", buffer.getvalue())


def test_format_from_filename():
    assert formats.format_from_filename("eleves.XLSX") == "xlsx"
    assert formats.format_from_filename("export.ods") == "ods"
    assert formats.format_from_filename("liste.csv") == "csv"
    assert formats.format_from_filename("presse-papiers.txt") == "tsv"
    assert formats.format_from_filename("image.png") is None
    assert formats.format_from_filename(None) is None
