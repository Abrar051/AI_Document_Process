import csv

import openpyxl
import pytest

from backend.app.processing.spreadsheet import SpreadsheetProcessingError, extract_spreadsheet


def test_xlsx_reads_all_sheets(tmp_path):
    path = tmp_path / "invoice.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Invoice"
    sheet.append(["Item", "Amount"])
    sheet.append(["Paper", 12.5])
    second = workbook.create_sheet("Tax")
    second.append(["Rate", "Value"])
    second.append([0.1, 1.25])
    workbook.save(path)

    text, tables, metadata = extract_spreadsheet(path, ".xlsx")

    assert metadata["sheet_count"] == 2
    assert [table["name"] for table in tables] == ["Invoice", "Tax"]
    assert "Paper" in text and "Tax" in text


def test_csv_sniffs_semicolon_delimiter(tmp_path):
    path = tmp_path / "invoice.csv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, delimiter=";")
        writer.writerow(["invoice_number", "total"])
        writer.writerow(["A-100", "25.00"])

    text, tables, _ = extract_spreadsheet(path, ".csv")

    assert tables[0]["headers"] == ["invoice_number", "total"]
    assert tables[0]["rows"][0]["invoice_number"] == "A-100"
    assert "total: 25.0" in text


def test_corrupt_workbook_returns_processing_error(tmp_path):
    path = tmp_path / "broken.xlsx"
    path.write_bytes(b"not a workbook")
    with pytest.raises(SpreadsheetProcessingError):
        extract_spreadsheet(path, ".xlsx")