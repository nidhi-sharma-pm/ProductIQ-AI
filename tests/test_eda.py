"""Check analysis edge cases using fictional data, not customer records."""

from local_fixture_mode import setUpModule, tearDownModule

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from services.eda import analyze, fingerprint, load_data, render_report


class EdaTests(unittest.TestCase):
    def make_csv(self, directory):
        row = {
            "Complaint ID": "0001", "Company": "Fictional Company A", "Issue": "Purchase problem",
            "Sub-issue": "Dispute", "Date received": "2026-01-15T10:00:00Z",
            "Date sent to company": "2026-01-16T10:00:00Z", "Timely response?": "Yes",
            "ZIP code": "00123", "State": "NY", "Tags": "None",
        }
        records = [
            row, row.copy(), dict(row, Issue="Different problem"),
            dict(row, **{"Complaint ID": "0002", "Date received": "2026-03-15T10:00:00Z",
                         "Date sent to company": "2026-03-14T10:00:00Z", "Timely response?": "No"}),
            dict(row, **{"Complaint ID": "0003", "Date received": "2026-04-08T10:00:00Z",
                         "Date sent to company": "2026-04-09T10:00:00Z", "Timely response?": "Unknown",
                         "Sub-issue": "   ", "ZIP code": "XXXXX", "State": "New York"}),
        ]
        path = Path(directory) / "fictional.csv"
        pd.DataFrame(records).to_csv(path, index=False)
        return path

    def test_duplicates_dates_months_and_unknown_denominators(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory)
            before = fingerprint(path)
            raw, frame, types = load_data(path)
            stats = analyze(raw, frame, types, "2026-04-01T00:00:00Z")
            self.assertEqual(stats["duplicate_rows"], 1)
            self.assertEqual(stats["repeated_ids"], 1)
            self.assertEqual(stats["extra_id_rows"], 2)
            self.assertEqual(stats["participating_id_rows"], 3)
            self.assertEqual(stats["conflicting_ids"], 1)
            self.assertEqual(stats["sent_before_received"], 1)
            self.assertEqual(stats["dates"]["Date received"]["future"], 1)
            self.assertEqual(stats["dates"]["Date sent to company"]["future"], 1)
            self.assertEqual(stats["months"]["Complaints"].tolist(), [3, 0, 1, 1])
            self.assertTrue(stats["months"]["Comparable MoM"].isna().all())
            self.assertEqual(stats["timely_yes"], 3)
            self.assertEqual(stats["timely_no"], 1)
            self.assertEqual(stats["timely_unrecognized"], 1)
            self.assertEqual(stats["companies"][0]["Timely rate"], 75.0)
            self.assertFalse(stats["narrative_column"])
            self.assertEqual(stats["narrative_count"], 0)
            self.assertEqual(frame.loc[0, "Complaint ID"], "0001")
            self.assertEqual(frame.loc[0, "ZIP code"], "00123")
            self.assertEqual(stats["missing"]["Tags"], 5)
            self.assertEqual(stats["missing"]["Sub-issue"], 1)
            report = render_report(stats, path, before, path.stat().st_size)
            self.assertIn("75.00%", report)
            self.assertIn("Narrative-based RAG: not suitable", report)
            self.assertNotIn("0001", report)
            self.assertEqual(fingerprint(path), before)

    def test_missing_ids_invalid_dates_and_optional_narrative(self):
        frame = pd.DataFrame({
            "Complaint ID": ["1", pd.NA, pd.NA], "Company": ["Fictional A"] * 3,
            "Issue": ["Issue A"] * 3, "Date received": ["invalid", "2026-01-01", "2026-01-02"],
            "Consumer complaint narrative": ["Fictional example text", pd.NA, "   "],
        }, dtype="string")
        raw = frame.fillna("")
        clean = frame.apply(lambda column: column.str.strip().replace("", pd.NA))
        stats = analyze(raw, clean, frame.dtypes.astype(str).to_dict(), "2026-02-01")
        self.assertEqual(stats["missing_ids"], 2)
        self.assertEqual(stats["repeated_ids"], 0)
        self.assertEqual(stats["dates"]["Date received"]["invalid"], 1)
        self.assertTrue(stats["narrative_column"])
        self.assertEqual(stats["narrative_count"], 1)
        report = render_report(stats, Path("fictional.csv"), "test-hash", 0)
        self.assertIn("33.33%", report)
        self.assertNotIn("Fictional example text", report)

    def test_empty_or_missing_required_columns_fail_clearly(self):
        empty = pd.DataFrame(columns=["Date received", "Company", "Issue", "Complaint ID"])
        with self.assertRaisesRegex(ValueError, "no complaint rows"):
            analyze(empty, empty, {})
        with self.assertRaisesRegex(ValueError, "Missing required columns"):
            analyze(pd.DataFrame(), pd.DataFrame(), {})


if __name__ == "__main__":
    unittest.main()
