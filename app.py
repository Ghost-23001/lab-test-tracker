import csv
import io
import os
import sqlite3
from datetime import date
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for


ROOT = Path(__file__).resolve().parent
REQUIRED_COLUMNS = {"test_date", "test_name", "category"}




def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "local-development-key"),
        DATABASE=os.environ.get(
            "LAB_TESTS_DATABASE", str(Path(app.instance_path) / "lab_tests.sqlite3")
        ),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(app.config["DATABASE"])
    try:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS lab_tests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                test_date TEXT NOT NULL,
                test_name TEXT NOT NULL,
                category TEXT NOT NULL
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_lab_tests_date ON lab_tests(test_date)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_lab_tests_category ON lab_tests(category)"
        )
        db.commit()
    finally:
        db.close()

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    def parse_test_date(value):
        value = (value or "").strip()
        try:
            parsed = date.fromisoformat(value)
        except ValueError as error:
            raise ValueError("Dates must use YYYY-MM-DD format.") from error
        if parsed.isoformat() != value:
            raise ValueError("Dates must use YYYY-MM-DD format.")
        return value

    def validate_test(test_date, test_name, category):
        parsed_date = parse_test_date(test_date)
        test_name = (test_name or "").strip()
        category = (category or "").strip()
        if not test_name or not category:
            raise ValueError("Test name and category are required.")
        if len(test_name) > 200 or len(category) > 100:
            raise ValueError("Test name is limited to 200 characters and category to 100.")
        return parsed_date, test_name, category

    @app.get("/")
    def dashboard():
        today = date.today()
        default_start = today.replace(day=1).isoformat()
        start = request.args.get("start_date", default_start)
        end = request.args.get("end_date", today.isoformat())
        try:
            start = parse_test_date(start)
            end = parse_test_date(end)
            if start > end:
                raise ValueError("Start date must be on or before end date.")
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("dashboard"))

        db = get_db()
        summary = db.execute(
            """
            SELECT category, COUNT(*) AS test_count
            FROM lab_tests
            WHERE test_date BETWEEN ? AND ?
            GROUP BY category
            ORDER BY test_count DESC, category COLLATE NOCASE ASC
            """,
            (start, end),
        ).fetchall()
        records = db.execute(
            """
            SELECT test_date, test_name, category
            FROM lab_tests
            WHERE test_date BETWEEN ? AND ?
            ORDER BY test_date DESC, id DESC
            """,
            (start, end),
        ).fetchall()
        total = sum(row["test_count"] for row in summary)
        test_types = db.execute(
            """
            SELECT COUNT(DISTINCT test_name) AS type_count
            FROM lab_tests
            WHERE test_date BETWEEN ? AND ?
            """,
            (start, end),
        ).fetchone()["type_count"]
        return render_template(
            "index.html",
            start_date=start,
            end_date=end,
            summary=summary,
            records=records,
            total=total,
            test_types=test_types,
        )

    @app.post("/tests")
    def add_test():
        try:
            values = validate_test(
                request.form.get("test_date"),
                request.form.get("test_name"),
                request.form.get("category"),
            )
            with get_db() as db:
                db.execute(
                    "INSERT INTO lab_tests (test_date, test_name, category) VALUES (?, ?, ?)",
                    values,
                )
            flash("Lab test added.", "success")
        except ValueError as error:
            flash(str(error), "error")
        return redirect(url_for("dashboard"))

    @app.post("/import")
    def import_csv():
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            flash("Choose a CSV file to import.", "error")
            return redirect(url_for("dashboard"))

        try:
            content = uploaded.stream.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(content))
            if reader.fieldnames is None:
                raise ValueError("The CSV file is empty.")
            reader.fieldnames = [name.strip().lower() for name in reader.fieldnames]
            missing = REQUIRED_COLUMNS.difference(reader.fieldnames)
            if missing:
                raise ValueError(
                    "CSV is missing required columns: "
                    + ", ".join(sorted(missing))
                    + "."
                )

            rows = []
            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError("Row {} has more columns than the header.".format(row_number))
                if not any((value or "").strip() for value in row.values()):
                    continue
                try:
                    rows.append(
                        validate_test(
                            row.get("test_date"), row.get("test_name"), row.get("category")
                        )
                    )
                except ValueError as error:
                    raise ValueError("Row {}: {}".format(row_number, error)) from error
            if not rows:
                raise ValueError("The CSV file contains no lab-test rows.")

            with get_db() as db:
                db.executemany(
                    "INSERT INTO lab_tests (test_date, test_name, category) VALUES (?, ?, ?)",
                    rows,
                )
            flash("Imported {} lab test(s).".format(len(rows)), "success")
        except (UnicodeDecodeError, csv.Error, ValueError) as error:
            flash("Import failed: {}".format(error), "error")
        return redirect(url_for("dashboard"))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
