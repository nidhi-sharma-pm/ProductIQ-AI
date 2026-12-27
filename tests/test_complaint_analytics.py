"""Independent calculations, synthetic edge cases, and CFPB-only UI checks."""

from local_fixture_mode import setUpModule, tearDownModule
from dataclasses import replace
from datetime import date
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest
from services.preprocessing import load_cfpb_cleaned
from services.dashboard_analytics import monthly_complaints, category_distribution
from services.complaint_analytics import (
    AnalyticsFilters, MISSING, apply_filters, options, summary_kpis, issue_growth, issue_trends,
    company_summary, issue_company_matrix, geographic_distribution, subissue_distribution,
    search_records, record_table, csv_bytes, key_findings,
)
from services.data_loading import load_dataset
from components.complaint_charts import local_basemap, state_map

APP = Path(__file__).resolve().parents[1] / "app.py"


def growth_fixture():
    # A: +50% on a sufficient baseline; B: new; C: too small to rank;
    # D: -100% on a sufficient baseline. April is deliberately excluded.
    records = []
    for month, issue, count in [("2026-02", "A", 20), ("2026-03", "A", 30),
                                ("2026-03", "B", 9), ("2026-02", "C", 19), ("2026-03", "C", 38),
                                ("2026-02", "D", 20), ("2026-04", "A", 100)]:
        records.extend([{"issue": issue, "date_received": month + "-15", "is_potentially_incomplete_month": month == "2026-04"}] * count)
    frame = pd.DataFrame(records)
    frame["date_received"] = pd.to_datetime(frame.date_received, utc=True)
    frame["is_potentially_incomplete_month"] = frame.is_potentially_incomplete_month.astype("boolean")
    return frame


class CalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frame = load_cfpb_cleaned()

    def test_eda_baselines(self):
        frame = self.frame
        result = summary_kpis(frame)
        self.assertEqual((len(frame), frame.company.nunique(), frame.issue.nunique(), frame.sub_issue.nunique()), (21694, 2, 16, 53))
        self.assertEqual((result["yes"], result["no"], result["progress"], result["top_count"]), (21650, 44, 1404, 7246))
        self.assertAlmostEqual(result["top_share"], 7246 / 21694 * 100)
        self.assertAlmostEqual(result["late_rate"], 44 / 21694 * 100)

    def test_each_and_combined_filters_match_independent_masks(self):
        frame = self.frame
        company = frame.company.iloc[0]
        issue = frame.issue.value_counts().index[0]
        sub = frame.loc[frame.issue.eq(issue), "sub_issue"].dropna().iloc[0]
        state = frame.state.dropna().iloc[0]
        response = frame.company_response_to_consumer.iloc[0]
        cases = [AnalyticsFilters(companies=(company,)), AnalyticsFilters(issue=issue), AnalyticsFilters(sub_issue=sub),
                 AnalyticsFilters(state=state), AnalyticsFilters(response=response), AnalyticsFilters(timely="no"),
                 AnalyticsFilters(dates=(date(2026, 4, 1), date(2026, 10, 31))),
                 AnalyticsFilters((company,), (date(2026, 4, 1), date(2026, 10, 31)), issue, sub, state, response, "yes")]
        for spec in cases:
            with self.subTest(spec=spec):
                mask = pd.Series(True, index=frame.index)
                if spec.companies:
                    mask &= frame.company.isin(spec.companies)
                if spec.dates:
                    mask &= frame.date_received.dt.date.between(*spec.dates)
                for value, column in [(spec.issue, "issue"), (spec.sub_issue, "sub_issue"), (spec.state, "state"), (spec.response, "company_response_to_consumer"), (spec.timely, "timely_response_standardized")]:
                    if value is not None:
                        mask &= frame[column].eq(value).fillna(False)
                pd.testing.assert_frame_equal(apply_filters(frame, spec), frame.loc[mask])

    def test_missing_values_and_zero_denominators(self):
        selected = apply_filters(self.frame, AnalyticsFilters(sub_issue=MISSING))
        self.assertEqual(len(selected), 24)
        self.assertTrue(selected.sub_issue.isna().all())
        frame = self.frame.head(3).copy()
        frame["timely_response_standardized"] = ["unknown", pd.NA, "unexpected"]
        frame["company"] = pd.NA
        summary = summary_kpis(frame)
        self.assertIsNone(summary["late_rate"])
        self.assertEqual(summary["unknown"], 3)
        self.assertEqual(len(apply_filters(frame, AnalyticsFilters(companies=(MISSING,)))), 3)
        self.assertEqual(company_summary(frame)["Company"].iloc[0], "Unknown company")

    def test_parent_subissue_denominator(self):
        issue = self.frame.issue.value_counts().index[0]
        parent, counts = subissue_distribution(self.frame, issue)
        self.assertEqual(len(parent), 7246)
        self.assertEqual(counts.complaints.sum(), 7246)
        self.assertAlmostEqual(counts.share.sum(), 100)
        self.assertEqual(counts.complaints.iloc[0], 6208)

    def test_growth_threshold_new_zero_and_negative_changes(self):
        frame = growth_fixture()
        monthly = monthly_complaints(frame)
        result = issue_growth(frame, monthly)
        self.assertEqual((result.previous, result.current), ("2026-02", "2026-03"))
        table = result.table.set_index("Issue")
        self.assertEqual(table.loc["A", "Previous period"], 20)
        self.assertEqual(table.loc["A", "Percentage change"], 50)
        self.assertEqual(table.loc["D", "Percentage change"], -100)
        self.assertTrue(table.loc["A", "Rank eligible"])
        self.assertFalse(table.loc["C", "Rank eligible"])
        self.assertTrue(pd.isna(table.loc["C", "Percentage change"]))
        self.assertEqual(table.loc["B", "Baseline status"], "New / insufficient baseline")
        self.assertTrue(pd.isna(table.loc["B", "Percentage change"]))

    def test_partial_and_insufficient_months(self):
        frame = growth_fixture()
        monthly = monthly_complaints(frame, (date(2026, 2, 15), date(2026, 4, 30)), frame)
        result = issue_growth(frame, monthly)
        self.assertTrue(result.table.empty)
        self.assertIn("two eligible", result.message)
        result = issue_growth(self.frame, monthly_complaints(self.frame))
        self.assertEqual((result.previous, result.current), ("2026-10", "2026-11"))
        monthly = monthly_complaints(self.frame)
        monthly.loc[monthly.label.eq("2026-10"), ["eligible", "coverage"]] = [False, "Coverage unknown"]
        self.assertEqual(issue_growth(self.frame, monthly).previous, "2026-09")

    def test_trend_shares_use_all_monthly_records(self):
        monthly = monthly_complaints(self.frame)
        issue = self.frame.issue.value_counts().index[0]
        trend = issue_trends(self.frame, monthly, [issue])
        for row in trend.itertuples():
            month_mask = self.frame.date_received.dt.strftime("%Y-%m").eq(row.label)
            denominator = int(month_mask.sum())
            numerator = int((month_mask & self.frame.issue.eq(issue)).sum())
            self.assertEqual(row.complaints, numerator)
            self.assertAlmostEqual(row.share, numerator / denominator * 100)

    def test_company_normalization_and_response_rates(self):
        summary = company_summary(self.frame).set_index("Company")
        for company, group in self.frame.groupby("company"):
            row = summary.loc[company]
            self.assertEqual(row["Total complaints"], len(group))
            known = group.timely_response_is_timely.dropna()
            self.assertAlmostEqual(row["Timely response (%)"], known.sum() / len(known) * 100)
            monetary = group.company_response_to_consumer.eq("Closed with monetary relief").sum()
            self.assertAlmostEqual(row["Monetary relief (%)"], monetary / len(group) * 100)
        counts, percentages = issue_company_matrix(self.frame), issue_company_matrix(self.frame, True)
        for company in counts:
            self.assertAlmostEqual(percentages[company].sum(), 100)
            self.assertEqual(counts[company].sum(), int(self.frame.company.eq(company).sum()))
        self.assertAlmostEqual(summary["Share (%)"].sum(), 100)

    def test_geography_totals_local_asset_and_no_external_tiles(self):
        geometry = local_basemap()
        self.assertEqual(len(geometry["features"]), 50)
        supported = {feature["id"] for feature in geometry["features"]}
        mapped, unmapped, missing = geographic_distribution(self.frame, supported)
        self.assertEqual((mapped.complaints.sum(), unmapped.complaints.sum(), missing), (21331, 209, 154))
        self.assertEqual(mapped.complaints.sum() + unmapped.complaints.sum() + missing, len(self.frame))
        figure = state_map(mapped, geometry)
        self.assertEqual(figure.layout.map.style, "white-bg")
        self.assertEqual(sum(figure.data[0].z), mapped.complaints.sum())

    def test_search_and_csv_export_preserve_full_filtered_records(self):
        selected = apply_filters(self.frame, AnalyticsFilters(timely="no"))
        before = selected.copy(deep=True)
        data = csv_bytes(selected)
        reloaded = pd.read_csv(StringIO(data.decode("utf-8-sig")), dtype="string", keep_default_na=False)
        self.assertEqual(reloaded.shape, selected.shape)
        self.assertEqual(reloaded.complaint_id.tolist(), selected.complaint_id.tolist())
        self.assertEqual(len(reloaded), 44)
        query = selected.complaint_id.iloc[0]
        searched = search_records(selected, query)
        self.assertTrue(searched.complaint_id.str.contains(query, regex=False).all())
        self.assertEqual(len(search_records(selected, "[literal regex characters]")), 0)
        self.assertIn("Complaint ID", record_table(selected))
        self.assertNotIn("Consumer complaint narrative", record_table(selected))
        pd.testing.assert_frame_equal(selected, before)

    def test_active_tab_findings_use_different_calculated_evidence(self):
        frame = self.frame
        monthly = monthly_complaints(frame)
        growth = issue_growth(frame, monthly)
        codes = {feature["id"] for feature in local_basemap()["features"]}
        issue = frame.issue.value_counts().index[0]
        for tab in ["Issue Analysis", "Company Comparison", "Response & Geography"]:
            observations, question = key_findings(tab, frame, monthly, growth, issue, codes)
            self.assertTrue(3 <= len(observations) <= 5)
            self.assertTrue(question)
            text = " ".join(observations)
            self.assertIn({"Issue Analysis": "7,246", "Company Comparison": "15,373", "Response & Geography": "21,650"}[tab], text)


class ComplaintPageTests(unittest.TestCase):
    def app(self):
        app = AppTest.from_file(str(APP), default_timeout=60).run()
        return app.switch_page("pages/complaint_analytics.py").run()

    def test_page_baselines_tabs_and_download_controls(self):
        with patch("services.data_loading.load_dataset", wraps=load_dataset) as loader:
            app = self.app()
        self.assertTrue(all(call.args == ("cfpb",) for call in loader.call_args_list))
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([metric.value for metric in app.metric], ["21,694", "33.40%", "1,404", "0.20%"])
        self.assertEqual([tab.label for tab in app.tabs], ["Issue Analysis", "Company Comparison", "Response & Geography"])
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertIn("Key Findings", [item.value for item in app.subheader])

    def test_cascading_subissues_and_combined_filters_then_reset(self):
        frame = load_cfpb_cleaned()
        issue = frame.issue.value_counts().index[0]
        sub = frame.loc[frame.issue.eq(issue), "sub_issue"].dropna().iloc[0]
        app = self.app()
        app.selectbox(key="ca_issue").select(issue).run()
        expected_subs = set(frame.loc[frame.issue.eq(issue), "sub_issue"].dropna())
        self.assertEqual(set(app.selectbox(key="ca_sub_issue").options) - {"All sub-issues", "Unspecified"}, expected_subs)
        app.selectbox(key="ca_sub_issue").select(sub).run()
        self.assertEqual(app.metric[0].value, f"{(frame.issue.eq(issue) & frame.sub_issue.eq(sub)).sum():,}")
        other_issue = next(value for value in frame.issue.unique() if value != issue and sub not in frame.loc[frame.issue.eq(value), "sub_issue"].dropna().unique())
        app.selectbox(key="ca_issue").select(other_issue).run()
        self.assertIsNone(app.selectbox(key="ca_sub_issue").value)
        next(button for button in app.button if button.label == "Reset all filters").click().run()
        self.assertEqual(app.metric[0].value, "21,694")
        self.assertEqual(app.multiselect(key="ca_companies").value, [])
        self.assertIsNone(app.selectbox(key="ca_issue").value)
        self.assertIsNone(app.selectbox(key="ca_sub_issue").value)

    def test_multicompany_late_filter_and_active_tab_preservation(self):
        frame = load_cfpb_cleaned()
        company = sorted(frame.company.unique())[0]
        app = self.app()
        app.multiselect(key="ca_companies").set_value([company]).run()
        app.selectbox(key="ca_timely").select("no").run()
        self.assertEqual(app.metric[0].value, "44")
        self.assertEqual(app.metric[3].value, "100.00%")
        for tab in ["Company Comparison", "Response & Geography", "Issue Analysis"]:
            app.session_state["ca_tab"] = tab
            app.run()
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.multiselect(key="ca_companies").value, [company])
            self.assertEqual(app.selectbox(key="ca_timely").value, "no")
            self.assertEqual(app.metric[0].value, "44")

    def test_invalid_date_and_empty_results(self):
        app = self.app()
        first = app.date_input[0].value[0]
        app.date_input[0].set_value((first,)).run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("both a start date", app.warning[0].value)
        self.assertEqual(len(app.metric), 0)
        next(button for button in app.button if button.label == "Reset all filters").click().run()
        frame = load_cfpb_cleaned()
        counts = frame.groupby(frame.date_received.dt.date).size()
        # A synthetic empty filter result exercises the page without altering any files.
        with patch("services.complaint_analytics.apply_filters", return_value=frame.iloc[:0]):
            app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 0)
        self.assertTrue(any("No complaints match" in item.value for item in app.info))

    def test_show_all_and_records_search(self):
        app = self.app()
        app.checkbox(key="ca_show_all").check().run()
        self.assertEqual(len(app.exception), 0)
        app.text_input(key="ca_search").set_value("unique-impossible-search-token").run()
        self.assertTrue(any("No complaint records match" in item.value for item in app.info))
        self.assertEqual(app.metric[0].value, "21,694")


if __name__ == "__main__":
    unittest.main()
