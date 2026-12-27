"""Data aggregation, chart integrity, and read-only cache behavior."""

from local_fixture_mode import setUpModule, tearDownModule
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from components.charts import monthly_figure, issues_figure
from services.dashboard_analytics import complaint_kpis, monthly_complaints, top_issues
from services.data_loading import load_dataset, clear_data_cache
from services.preprocessing import load_cfpb_cleaned
from services.dashboard_analytics import (filter_complaints, date_bounds, validate_date_range,
    monthly_company_complaints, company_comparison, response_breakdown, business_insights)
from components.charts import distribution_figure
from datetime import date


class DashboardAnalyticsTests(unittest.TestCase):
    def test_actual_kpis_and_chart_counts_reconcile(self):
        frame = load_cfpb_cleaned()
        summary = complaint_kpis(frame)
        self.assertEqual(summary["total"], 21694)
        self.assertEqual(summary["companies"], 2)
        self.assertEqual(summary["issues"], 16)
        self.assertAlmostEqual(summary["timely_rate"], 21650 / 21694 * 100)
        monthly = monthly_complaints(frame)
        expected = frame.groupby(frame.date_received.dt.strftime("%Y-%m")).size()
        self.assertEqual(monthly.set_index("label").complaints.to_dict(), expected.to_dict())
        self.assertEqual(monthly.complaints.sum(), len(frame))
        figure = monthly_figure(monthly)
        self.assertEqual(list(figure.data[0].y), monthly.complaints.tolist())
        self.assertEqual(list(figure.data[1].y), [255, 1273])
        issues = top_issues(frame)
        self.assertEqual(issues.complaints.tolist(), [7246, 3214, 1873, 1767, 1766])
        bar = issues_figure(issues)
        self.assertEqual(list(bar.data[0].x), issues.complaints.tolist())
        self.assertTrue(any("<br>" in label for label in bar.layout.yaxis.ticktext))

    def test_unknown_timely_flags_and_missing_dates(self):
        frame = pd.DataFrame({
            "company": ["A", "A", "B", None], "issue": ["Fees", "Fees", "Payments", None],
            "timely_response_standardized": ["yes", "no", "unknown", None],
            "date_received": ["2026-01-02T00:00:00Z", "2026-03-02T00:00:00Z", None, "invalid"],
            "is_potentially_incomplete_month": pd.Series([True, True, pd.NA, pd.NA], dtype="boolean"),
        })
        summary = complaint_kpis(frame)
        self.assertEqual(summary["timely_rate"], 50)
        self.assertEqual(summary["timely_unknown"], 2)
        monthly = monthly_complaints(frame)
        self.assertEqual(monthly.complaints.tolist(), [1, 0, 1])
        self.assertEqual(monthly.coverage.tolist(), ["Potentially incomplete", "Within observed span", "Potentially incomplete"])
        frame["timely_response_standardized"] = "unknown"
        self.assertIsNone(complaint_kpis(frame)["timely_rate"])
        self.assertTrue(monthly_complaints(frame.iloc[2:]).empty)


class DatasetLoadingTests(unittest.TestCase):
    def tearDown(self):
        clear_data_cache()

    def test_missing_malformed_and_empty_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "processed.csv"
            self.assertEqual(load_dataset("cfpb", path).status, "Missing")
            path.write_text("")
            self.assertEqual(load_dataset("cfpb", path).status, "Empty")
            path.write_text("wrong,columns\n1,2\n")
            self.assertEqual(load_dataset("cfpb", path).status, "Needs attention")
            load_cfpb_cleaned().iloc[:0].to_csv(path, index=False)
            result = load_dataset("cfpb", path)
            self.assertEqual(result.status, "Empty")
            self.assertEqual(len(result.frame.columns), 35)

    def test_cache_refresh_file_updates_and_copy_isolation(self):
        clear_data_cache()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "processed.csv"
            frame = load_cfpb_cleaned().head(2)
            frame.to_csv(path, index=False)
            with patch("services.data_loading.load_cfpb_cleaned", wraps=load_cfpb_cleaned) as reader:
                first = load_dataset("cfpb", path)
                first.frame.loc[0, "company"] = "Changed only in memory"
                second = load_dataset("cfpb", path)
                self.assertEqual(reader.call_count, 1)
                self.assertNotEqual(second.frame.loc[0, "company"], "Changed only in memory")
                clear_data_cache()
                load_dataset("cfpb", path)
                self.assertEqual(reader.call_count, 2)
                frame.iloc[:1].to_csv(path, index=False)
                updated = load_dataset("cfpb", path)
                self.assertEqual(reader.call_count, 3)
                self.assertEqual(len(updated.frame), 1)


class WeekOneAnalysisTests(unittest.TestCase):
    def test_inclusive_utc_dates_combinations_and_source_unchanged(self):
        frame = load_cfpb_cleaned()
        before = frame.copy(deep=True)
        company = frame.company.iloc[0]
        issue = frame.issue.value_counts().index[0]
        window = (date(2026, 2, 1), date(2026, 5, 31))
        expected = frame.loc[frame.company.eq(company) & frame.issue.eq(issue)
                             & frame.date_received.dt.date.ge(window[0]) & frame.date_received.dt.date.le(window[1])]
        actual = filter_complaints(frame, company, window, issue)
        pd.testing.assert_frame_equal(expected, actual)
        pd.testing.assert_frame_equal(frame, before)
        tiny = pd.DataFrame({"date_received": pd.to_datetime(["2026-01-02T00:00:00Z", "2026-01-02T23:59:59Z", "2026-01-03T00:00:00Z"], utc=True)})
        self.assertEqual(len(filter_complaints(tiny, date_range=(date(2026, 1, 2), date(2026, 1, 2)))), 2)

    def test_invalid_ranges_and_missing_dates_are_handled(self):
        for value in [(), (date(2026, 1, 1),), (date(2026, 2, 1), date(2026, 1, 1)), ("bad", "bad")]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_date_range(value)
        frame = pd.DataFrame({"date_received": pd.to_datetime(["2026-01-01", None, "2026-02-01"], utc=True)})
        self.assertEqual(len(filter_complaints(frame, date_range=date_bounds(frame))), 3)
        self.assertEqual(len(filter_complaints(frame, date_range=(date(2026, 1, 1), date(2026, 1, 1)))), 1)

    def test_company_series_distributions_and_figures_reconcile(self):
        frame = load_cfpb_cleaned()
        monthly = monthly_complaints(frame)
        series = monthly_company_complaints(frame, monthly)
        self.assertEqual(series.groupby("label").complaints.sum().to_dict(), monthly.set_index("label").complaints.to_dict())
        expected = frame.groupby("company").size().to_dict()
        self.assertEqual(series.groupby("company").complaints.sum().to_dict(), expected)
        figure = monthly_figure(monthly, series)
        self.assertEqual(len(figure.data), 2)
        self.assertEqual(sum(sum(trace.y) for trace in figure.data), len(frame))
        for distribution, column in [(company_comparison(frame), "company"), (response_breakdown(frame), "company_response_to_consumer")]:
            self.assertEqual(distribution.complaints.sum(), len(frame))
            self.assertAlmostEqual(distribution.share.sum(), 100)
            chart = distribution_figure(distribution, column)
            self.assertEqual(list(chart.data[0].x), distribution.complaints.tolist())
            self.assertTrue(all("%" in value for value in chart.data[0].text))

    def test_partial_filter_months_are_ineligible_for_peak_insights(self):
        frame = load_cfpb_cleaned()
        window = (date(2026, 3, 10), date(2026, 5, 20))
        selected = filter_complaints(frame, date_range=window)
        monthly = monthly_complaints(selected, window, frame)
        self.assertEqual(monthly.coverage.tolist(), ["Partial date selection", "Within observed span", "Partial date selection"])
        insights = dict(business_insights(selected, monthly))
        self.assertIn("April 2026", insights["Highest eligible month"])
        one_day = (date(2026, 3, 10), date(2026, 3, 10))
        selected = filter_complaints(frame, date_range=one_day)
        insights = dict(business_insights(selected, monthly_complaints(selected, one_day, frame)))
        self.assertIn("No eligible month", insights["Monthly comparison"])

    def test_dynamic_insights_and_missing_category_buckets(self):
        frame = load_cfpb_cleaned()
        insights = dict(business_insights(frame, monthly_complaints(frame)))
        self.assertIn("7,246", insights["Most reported issue"])
        self.assertIn("6,208", insights["Most reported sub-issue"])
        self.assertIn("1,404", insights["Complaints in progress"])
        self.assertIn("2,282", insights["Highest eligible month"])
        self.assertIn("October 2026", insights["Highest eligible month"])
        small = frame.head(2).copy()
        small["issue"] = pd.NA
        small["sub_issue"] = pd.NA
        small["company"] = pd.NA
        small["company_response_to_consumer"] = pd.NA
        self.assertEqual(top_issues(small).issue.iloc[0], "Unspecified issue")
        self.assertEqual(company_comparison(small).complaints.sum(), 2)
        self.assertEqual(response_breakdown(small).company_response_to_consumer.iloc[0], "Not recorded")
        self.assertIn("No labels are recorded", business_insights(small, monthly_complaints(small))[0][1])
        self.assertEqual(business_insights(small.iloc[:0], monthly_complaints(small.iloc[:0])), [])


if __name__ == "__main__":
    unittest.main()
