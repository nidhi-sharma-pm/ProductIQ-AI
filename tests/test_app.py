"""Week 1 Overview: native routes, filters, reset, and truthful empty states."""

from local_fixture_mode import setUpModule, tearDownModule
from datetime import date
from itertools import product
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from services.data_loading import DATASETS, DatasetResult, load_dataset, clear_data_cache
from services.preprocessing import load_cfpb_cleaned
from utils.navigation import SCREENS

APP = Path(__file__).resolve().parents[1] / "app.py"


class OverviewPageTests(unittest.TestCase):
    def app(self):
        return AppTest.from_file(str(APP), default_timeout=30).run()

    def assert_metrics(self, app, frame):
        self.assertEqual(len(app.exception), 0)
        if frame.empty:
            self.assertEqual(len(app.metric), 0)
            return
        known = frame["timely_response_is_timely"].dropna()
        rate = f"{100 * known.sum() / len(known):.2f}%" if len(known) else "—"
        self.assertEqual([metric.value for metric in app.metric], [f"{len(frame):,}", str(frame.company.nunique()), str(frame.issue.nunique()), rate])

    def test_unfiltered_overview_and_workspace_plus_utility_navigation(self):
        self.assertEqual(list(SCREENS), ["Overview", "Complaint Analytics", "Customer Explorer", "Product Opportunities", "PRD Studio", "Data Sources"])
        with patch("services.data_loading.load_dataset", wraps=load_dataset) as loader:
            app = self.app()
        self.assertTrue(all(call.args == ("cfpb",) for call in loader.call_args_list))
        self.assertEqual(app.title[0].value, "Overview")
        self.assert_metrics(app, load_cfpb_cleaned())
        self.assertEqual(len(app.get("plotly_chart")), 4)
        self.assertIn("Key Insights", [item.value for item in app.subheader])
        self.assertEqual(len(app.sidebar.radio), 0)
        self.assertTrue(any("Dataset coverage:" in item.value for item in app.caption))

    def test_every_navigation_destination_and_return_home(self):
        app = self.app()
        for title, screen in SCREENS.items():
            with self.subTest(page=title):
                app.switch_page(screen.path).run()
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(app.title[0].value, title)
                if title == "Complaint Analytics":
                    self.assertEqual(len(app.metric), 4)
                    self.assertEqual([tab.label for tab in app.tabs], ["Issue Analysis", "Company Comparison", "Response & Geography"])
                elif title == "Customer Explorer":
                    self.assertEqual(len(app.metric), 4)
                    self.assertEqual([tab.label for tab in app.tabs], ["Customer Explorer", "Intent Analysis", "Saved Evidence"])
                elif title == "Data Sources":
                    self.assertIn('Available Datasets', [item.value for item in app.subheader])
                    self.assertEqual(len(app.get('file_uploader')), 1)
                elif title == 'Product Opportunities':
                    self.assertEqual(len(app.metric),4)
                    self.assertEqual([tab.label for tab in app.tabs],['Discover Opportunities','Opportunity Backlog','Prioritization Matrix'])
                elif title == 'PRD Studio':
                    self.assertEqual([tab.label for tab in app.tabs],['Generate PRD','AI Product Challenger','PRD Library'])
                    self.assertEqual(len(app.metric),0)
                elif title != "Overview":
                    self.assertIn("Coming soon", " ".join(item.value for item in app.markdown))
                    self.assertEqual(len(app.metric), 0)
                    self.assertEqual(len(app.get("plotly_chart")), 0)
                    self.assertEqual(app.get("page_link")[0].proto.label, "Back to Overview")
        app.switch_page("pages/dashboard.py").run()
        self.assertEqual(app.title[0].value, "Overview")

    def test_individual_and_combined_filters_then_reset(self):
        frame = load_cfpb_cleaned()
        app = self.app()
        company = sorted(frame.company.dropna().unique())[0]
        app.selectbox(key="overview_company").select(company).run()
        self.assert_metrics(app, frame.loc[frame.company.eq(company)])
        app.selectbox(key="overview_company").set_value(None).run()
        issue = frame.issue.value_counts().index[0]
        app.selectbox(key="overview_issue").select(issue).run()
        self.assert_metrics(app, frame.loc[frame.issue.eq(issue)])
        app.selectbox(key="overview_issue").set_value(None).run()
        window = (date(2026, 3, 10), date(2026, 9, 20))
        app.date_input[0].set_value(window).run()
        dates = frame.date_received.dt.date
        date_mask = dates.ge(window[0]) & dates.le(window[1])
        self.assert_metrics(app, frame.loc[date_mask])
        app.selectbox(key="overview_company").select(company).run()
        app.selectbox(key="overview_issue").select(issue).run()
        self.assert_metrics(app, frame.loc[date_mask & frame.company.eq(company) & frame.issue.eq(issue)])
        for button in app.button:
            if button.label == "Reset filters":
                button.click().run()
                break
        self.assertIsNone(app.selectbox(key="overview_company").value)
        self.assertIsNone(app.selectbox(key="overview_issue").value)
        self.assertEqual(app.date_input[0].value, (dates.min(), dates.max()))
        self.assert_metrics(app, frame)

    def test_partial_date_selection_is_actionable_and_reset_recovers(self):
        app = self.app()
        app.date_input[0].set_value((app.date_input[0].value[0],)).run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("both a start date and an end date", app.warning[0].value)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.get("plotly_chart")), 0)
        next(button for button in app.button if button.label == "Reset filters").click().run()
        self.assertEqual(len(app.metric), 4)

    def test_empty_combination_shows_no_fabricated_metrics(self):
        frame = load_cfpb_cleaned()
        day = frame.date_received.min().date()
        on_day = frame.loc[frame.date_received.dt.date.eq(day)]
        present = set(zip(on_day.company, on_day.issue))
        company, issue = next(pair for pair in product(sorted(frame.company.unique()), sorted(frame.issue.unique())) if pair not in present)
        app = self.app()
        app.date_input[0].set_value((day, day)).run()
        app.selectbox(key="overview_company").select(company).run()
        app.selectbox(key="overview_issue").select(issue).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.get("plotly_chart")), 0)
        self.assertIn("No complaints match", app.info[0].value)

    def test_refresh_keeps_filter_selection(self):
        app = self.app()
        company = sorted(load_cfpb_cleaned().company.unique())[0]
        app.selectbox(key="overview_company").select(company).run()
        with patch("components.ui.clear_data_cache", wraps=clear_data_cache) as refresh:
            next(button for button in app.button if button.label == "Refresh data").click().run()
            refresh.assert_called_once()
        self.assertEqual(app.selectbox(key="overview_company").value, company)
        self.assertEqual(len(app.exception), 0)

    def test_unavailable_dataset_states_do_not_link_to_removed_pages(self):
        for status in ["Missing", "Empty", "Needs attention"]:
            with self.subTest(status=status):
                missing = DatasetResult(DATASETS["cfpb"], None, status, "No complaint data is available for this test.")
                with patch("services.data_loading.load_dataset", return_value=missing):
                    app = self.app()
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(len(app.metric), 0)
                self.assertEqual(len(app.get("plotly_chart")), 0)
                self.assertEqual(len(app.info) + len(app.warning), 1)
                self.assertEqual(len(app.get("page_link")), 0)


if __name__ == "__main__":
    unittest.main()
