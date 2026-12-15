"""Run the automated tests and write CSV and Excel test result reports.

Usage (from the project root):
    python test-report/generate_report.py
"""

import csv
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = REPORT_DIR.parent
JUNIT_FILE = REPORT_DIR / ".junit-report.xml"


def _collect_test_paths() -> list[str]:
    paths = [str(PROJECT_ROOT / "backend" / "tests")]
    smoke = REPORT_DIR / "automated_tests"
    if smoke.exists():
        paths.append(str(smoke))
    return paths


def _parse_junit(xml_path: Path) -> list[dict]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    rows: list[dict] = []
    for suite in suites:
        for case in suite.iter("testcase"):
            classname = case.get("classname", "")
            name = case.get("name", "")
            duration = float(case.get("time", "0") or 0)
            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            if failure is not None or error is not None:
                status = "Failed"
                node = failure if failure is not None else error
                message = (node.get("message") or "").strip().replace("\n", " ")
            elif skipped is not None:
                status = "Skipped"
                message = (skipped.get("message") or "").strip().replace("\n", " ")
            else:
                status = "Passed"
                message = ""
            test_file = classname.replace(".", "/") + ".py" if classname else name
            rows.append(
                {
                    "Test File": test_file,
                    "Test Name": name,
                    "Status": status,
                    "Duration (s)": round(duration, 4),
                    "Details": message[:200],
                }
            )
    return rows


def _write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["No", "Test File", "Test Name", "Status", "Duration (s)", "Details"])
        for index, row in enumerate(rows, start=1):
            writer.writerow(
                [
                    index,
                    row["Test File"],
                    row["Test Name"],
                    row["Status"],
                    row["Duration (s)"],
                    row["Details"],
                ]
            )


def _write_xlsx(rows: list[dict], summary: dict, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    status_fills = {
        "Passed": PatternFill("solid", fgColor="C6EFCE"),
        "Failed": PatternFill("solid", fgColor="FFC7CE"),
        "Skipped": PatternFill("solid", fgColor="FFEB9C"),
    }

    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    summary_sheet["A1"] = "Automated Test Result Report"
    summary_sheet["A1"].font = Font(bold=True, size=14, color="1F4E78")
    summary_sheet.merge_cells("A1:B1")
    summary_items = [
        ("Generated at (UTC)", summary["generated_at"]),
        ("Project", summary["project"]),
        ("Python", summary["python"]),
        ("Platform", summary["platform"]),
        ("Test command", summary["command"]),
        ("Total tests", summary["total"]),
        ("Passed", summary["passed"]),
        ("Failed", summary["failed"]),
        ("Skipped", summary["skipped"]),
        ("Pass rate", f"{summary['pass_rate']:.1f}%"),
        ("Total duration (s)", summary["duration"]),
    ]
    for offset, (label, value) in enumerate(summary_items, start=3):
        summary_sheet.cell(row=offset, column=1, value=label).font = Font(bold=True)
        summary_sheet.cell(row=offset, column=2, value=value)
        summary_sheet.cell(row=offset, column=1).border = border
        summary_sheet.cell(row=offset, column=2).border = border
    summary_sheet.column_dimensions["A"].width = 24
    summary_sheet.column_dimensions["B"].width = 90

    results_sheet = workbook.create_sheet("Test Results")
    headers = ["No", "Test File", "Test Name", "Status", "Duration (s)", "Details"]
    for column, header in enumerate(headers, start=1):
        cell = results_sheet.cell(row=1, column=column, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")
        cell.border = border
    for index, row in enumerate(rows, start=1):
        excel_row = index + 1
        values = [
            index,
            row["Test File"],
            row["Test Name"],
            row["Status"],
            row["Duration (s)"],
            row["Details"],
        ]
        for column, value in enumerate(values, start=1):
            cell = results_sheet.cell(row=excel_row, column=column, value=value)
            cell.border = border
            if column == 4:
                cell.fill = status_fills.get(row["Status"], PatternFill())
                cell.alignment = Alignment(horizontal="center")
    widths = [6, 42, 44, 10, 14, 40]
    for column, width in enumerate(widths, start=1):
        results_sheet.column_dimensions[get_column_letter(column)].width = width
    results_sheet.freeze_panes = "A2"
    results_sheet.auto_filter.ref = f"A1:F{max(1, len(rows) + 1)}"

    workbook.save(path)


def main() -> int:
    test_paths = _collect_test_paths()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT) + os.pathsep + env.get("PYTHONPATH", "")

    command = [sys.executable, "-m", "pytest", *test_paths, "-q", f"--junitxml={JUNIT_FILE}"]
    completed = subprocess.run(command, cwd=PROJECT_ROOT, env=env, text=True, capture_output=True)
    print(completed.stdout, end="")
    if completed.stderr:
        print(completed.stderr, end="")

    if not JUNIT_FILE.exists():
        print("JUnit report was not generated; cannot build results report.")
        return 1

    rows = _parse_junit(JUNIT_FILE)
    JUNIT_FILE.unlink(missing_ok=True)

    passed = sum(1 for row in rows if row["Status"] == "Passed")
    failed = sum(1 for row in rows if row["Status"] == "Failed")
    skipped = sum(1 for row in rows if row["Status"] == "Skipped")
    total = len(rows)
    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "project": str(PROJECT_ROOT),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "command": "python -m pytest backend/tests test-report/automated_tests -q",
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": (passed / total * 100.0) if total else 0.0,
        "duration": round(sum(row["Duration (s)"] for row in rows), 3),
    }

    csv_path = REPORT_DIR / "test_results.csv"
    xlsx_path = REPORT_DIR / "test_results.xlsx"
    _write_csv(rows, csv_path)
    _write_xlsx(rows, summary, xlsx_path)

    print(
        f"\nReport written:\n"
        f"  {csv_path}\n"
        f"  {xlsx_path}\n"
        f"Total: {total} | Passed: {passed} | Failed: {failed} | Skipped: {skipped}"
    )
    return 0 if completed.returncode == 0 else completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
