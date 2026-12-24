import io
import tempfile
import unittest
from pathlib import Path

from app import create_app


class LabTestTrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-key",
                "DATABASE": str(Path(self.temp_dir.name) / "tests.sqlite3"),
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_dashboard_counts_records_inclusive_of_both_dates(self):
        for test_date, name, category in (
            ("2026-03-01", "CBC", "Hematology"),
            ("2026-03-31", "CBC", "Hematology"),
            ("2026-04-01", "Glucose", "Chemistry"),
        ):
            response = self.client.post(
                "/tests",
                data={"test_date": test_date, "test_name": name, "category": category},
            )
            self.assertEqual(response.status_code, 302)

        response = self.client.get("/?start_date=2026-03-01&end_date=2026-03-31")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b">2<", response.data)
        self.assertIn(b"Hematology", response.data)
        self.assertNotIn(b"Glucose", response.data)

    def test_csv_import_is_all_or_nothing_for_invalid_rows(self):
        response = self.client.post(
            "/import",
            data={
                "file": (
                    io.BytesIO(
                        b"test_date,test_name,category\n"
                        b"2026-03-02,CBC,Hematology\n"
                        b"not-a-date,Glucose,Chemistry\n"
                    ),
                    "tests.csv",
                )
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        dashboard = self.client.get("/?start_date=2026-03-01&end_date=2026-03-31")
        self.assertIn(b"No tests found for these dates.", dashboard.data)
        self.assertIn(b"Import failed", dashboard.data)

    def test_csv_import_adds_valid_rows(self):
        response = self.client.post(
            "/import",
            data={
                "file": (
                    io.BytesIO(
                        b"test_date,test_name,category\n"
                        b"2026-03-02,CBC,Hematology\n"
                        b"2026-03-03,Glucose,Chemistry\n"
                    ),
                    "tests.csv",
                )
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        dashboard = self.client.get("/?start_date=2026-03-01&end_date=2026-03-31")
        self.assertIn(b"Imported 2 lab test(s).", dashboard.data)
        self.assertIn(b"Glucose", dashboard.data)


if __name__ == "__main__":
    unittest.main()
