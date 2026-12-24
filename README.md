# Lab Test Tracker

A small Flask and SQLite app for entering laboratory tests, assigning categories, and counting tests during an inclusive date range. It supports individual entry and bulk CSV import. No patient-level fields are collected.

## Run locally

Requires Python 3.9 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. Records are saved to `instance/lab_tests.sqlite3`. Set `LAB_TESTS_DATABASE` to use another SQLite file. The development server binds to localhost; do not expose it to a network without adding authentication and deployment hardening.

## Import a CSV

Use UTF-8 CSV with these required headers:

```csv
test_date,test_name,category
2026-12-01,Complete blood count,Hematology
```

Dates must be `YYYY-MM-DD`; test names and categories are required. The import is all-or-nothing: if a row is invalid, none of the file is added. Files are limited to 5 MB. `sample_lab_tests.csv` is included as an example.

## Date range behavior

The dashboard defaults to the current calendar month. Both endpoints are included in category totals and the detail list.
