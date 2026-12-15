# Test Report Folder

This small folder contains automated tests and the generated test result report.

## Contents

- `automated_tests/test_smoke.py` - small self-contained automated smoke tests covering health, authentication, validation, CSV extraction, image attachment processing, upload limits, and provider defaults.
- `generate_report.py` - runs the full backend test suite plus the smoke tests and writes the reports.
- `test_results.csv` - test result report in CSV format.
- `test_results.xlsx` - test result report in Excel format with a Summary sheet and a Test Results sheet.

## How to generate the report

From the project root (with the backend dependencies installed):

```powershell
python test-report/generate_report.py
```

The script runs:

```powershell
python -m pytest backend/tests test-report/automated_tests -q
```

It then writes `test_results.csv` and `test_results.xlsx` in this folder.

## Notes

- Tests use mongomock, a temporary test encryption key, and fake LLM providers.
- No paid API calls and no real database are used during automated tests.
- The smoke tests are compatible with the original backend and the standalone/repo backend.
