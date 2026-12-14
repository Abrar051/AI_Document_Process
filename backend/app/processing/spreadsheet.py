import csv
from pathlib import Path
from typing import Any

import pandas as pd


class SpreadsheetProcessingError(Exception):
    pass


def extract_spreadsheet(path: str | Path, extension: str) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    try:
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as file:
                sample = file.read(8192)
                file.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                except csv.Error:
                    dialect = csv.excel
                frame = pd.read_csv(file, sep=dialect.delimiter)
            tables.append(_frame_table("CSV", frame))
        else:
            sheets = pd.read_excel(path, sheet_name=None, engine="openpyxl" if extension == ".xlsx" else "xlrd")
            for name, frame in sheets.items():
                tables.append(_frame_table(str(name), frame))
    except Exception as exc:
        raise SpreadsheetProcessingError(f"Unable to parse spreadsheet: {exc}") from exc

    lines: list[str] = []
    for table in tables:
        lines.append(f"[Sheet: {table['name']}]\n" + "\n".join(
            " | ".join(f"{key}: {value}" for key, value in row.items() if value is not None)
            for row in table["rows"]
        ))
    return "\n\n".join(lines), tables, {"sheet_count": len(tables)}


def _frame_table(name: str, frame: pd.DataFrame) -> dict[str, Any]:
    frame = frame.where(pd.notna(frame), None)
    headers = [str(column) for column in frame.columns]
    rows = []
    for values in frame.itertuples(index=False, name=None):
        rows.append({header: _json_value(value) for header, value in zip(headers, values)})
    return {"name": name, "headers": headers, "rows": rows}


def _json_value(value: Any) -> Any:
    if hasattr(value, "item"):
        value = value.item()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value