"""BANKING77-only search, evidence lifecycle, and application regression tests."""

from local_fixture_mode import setUpModule, tearDownModule
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest

from services.preprocessing import load_banking77_cleaned
from services.data_loading import load_dataset
from services.customer_explorer import (filter_queries, available_intents, paginate, coverage_distribution,
    language_patterns, diverse_examples, intent_profile, research_questions, selection_changes, LENGTH_OPTIONS)
from services.evidence import (evidence_store, save_evidence, remove_evidence, update_note, clear_evidence, evidence_frame, evidence_csv, STATE_KEY)
from components.explorer_workspace import editor_changed

APP = Path(__file__).resolve().parents[1] / "app.py"


class QueryServicesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frame = load_banking77_cleaned()

    def test_actual_dataset_and_existing_mapping(self):
        frame = self.frame
        self.assertEqual((len(frame), frame.category.nunique(), frame.business_category.nunique()), (10003, 77, 9))
        self.assertEqual(frame[["text", "category"]].isna().sum().sum(), 0)
        self.assertTrue(frame.query_id.is_unique)
        self.assertEqual(coverage_distribution(frame, "business_category").examples.sum(), len(frame))

    def test_literal_case_insensitive_partial_and_label_search(self):
        frame = self.frame
        for query in ["refund", "REFUND", "refun", "can't", "?", ".", "[", "++", "Card Arrival"]:
            with self.subTest(query=query):
                expected = frame.loc[frame.text.str.contains(query, case=False, regex=False) | frame.intent_display.str.contains(query, case=False, regex=False)]
                pd.testing.assert_frame_equal(filter_queries(frame, query), expected)
        pd.testing.assert_frame_equal(filter_queries(frame, "refund"), filter_queries(frame, "REFUND"))
        self.assertGreater(len(filter_queries(frame, "Card Arrival")), 0)
        self.assertTrue(filter_queries(frame, "impossible-literal-token-XYZ").empty)

    def test_combined_category_intent_and_length(self):
        frame = self.frame
        category = frame.loc[frame.category.eq("card_arrival"), "business_category"].iloc[0]
        expected = frame.loc[frame.business_category.eq(category) & frame.category.eq("card_arrival") & frame.word_count.between(6, 20)]
        pd.testing.assert_frame_equal(filter_queries(frame, categories=[category], intents=["card_arrival"], length=LENGTH_OPTIONS[2]), expected)
        available = available_intents(frame, [category])
        self.assertIn("card_arrival", available)
        self.assertNotIn("request_refund", available)
        self.assertTrue(filter_queries(frame, categories=[category], intents=["request_refund"]).empty)

    def test_pagination_sorting_no_missing_or_repeated_records(self):
        frame = self.frame.head(53)
        seen = []
        for number in range(1, 7):
            page, actual, pages = paginate(frame, number, 10)
            self.assertEqual((actual, pages), (number, 6))
            seen.extend(page.query_id)
        self.assertEqual(seen, frame.query_id.tolist())
        self.assertEqual(len(paginate(frame, 999, 25)[0]), 3)
        ordered, _, _ = paginate(frame, 1, 50, "Word count")
        self.assertTrue(ordered.word_count.is_monotonic_increasing)
        self.assertEqual(paginate(frame.iloc[:0], 1, 10)[2], 1)
        with self.assertRaises(ValueError):
            paginate(frame, size=12)

    def test_language_preserves_negations_and_contiguous_phrases(self):
        words, phrases = language_patterns(("I cannot transfer money. I cannot transfer money!", "My card is not working; can't use card."))
        self.assertEqual(words.set_index("Term").loc["cannot", "Occurrences"], 2)
        self.assertIn("not", set(words.Term))
        self.assertIn("can't", set(words.Term))
        self.assertIn("not working", set(phrases.Term))
        self.assertIn("cannot transfer", set(phrases.Term))
        self.assertNotIn("card working", set(phrases.Term))

    def test_intent_profiles_and_diverse_examples_use_real_source_rows(self):
        frame = self.frame
        for intent in ["card_arrival", "card_delivery_estimate", "request_refund"]:
            result = intent_profile(frame, intent, 5)
            group = frame.loc[frame.category.eq(intent)]
            self.assertEqual(result["count"], len(group))
            self.assertAlmostEqual(result["average_words"], group.word_count.mean())
            self.assertAlmostEqual(result["share"], len(group) / len(frame) * 100)
            self.assertTrue(set(result["examples"].query_id).issubset(set(group.query_id)))
            self.assertLessEqual(len(result["examples"]), 5)
            self.assertTrue(result["examples"].text_review_normalized.is_unique)
            pd.testing.assert_frame_equal(diverse_examples(group), diverse_examples(group))
        rule, questions = research_questions("card_arrival")
        self.assertIn("delivery", rule)
        self.assertTrue(all(question.endswith("?") for question in questions))

    def test_checkbox_deltas_use_stable_ids_across_page_order(self):
        self.assertEqual(selection_changes(["a"], ["b", "c"], {0: {"Select": True}}), ["a", "b"])
        self.assertEqual(selection_changes(["a", "b"], ["b", "a"], {0: {"Select": False}}), ["a"])
        self.assertEqual(selection_changes(["a"], ["b"], {99: {"Select": True}}), ["a"])

    def test_editor_callback_keeps_previous_page_selection_and_opens_detail(self):
        class State(dict):
            __getattr__ = dict.__getitem__
            __setattr__ = dict.__setitem__
        state = State(ce_selected_ids=["earlier_page"], editor={"edited_rows": {1: {"Select": True}}})
        with patch("components.explorer_workspace.st.session_state", state):
            editor_changed("editor", ("first", "second"))
        self.assertEqual(state.ce_selected_ids, ["earlier_page", "second"])
        self.assertEqual(state.ce_detail, "second")


class EvidenceTests(unittest.TestCase):
    def test_bulk_saving_duplicates_notes_removal_and_confirmation(self):
        frame = load_banking77_cleaned().head(3)
        state = {}
        store = evidence_store(state)
        self.assertEqual(save_evidence(store, frame, frame.query_id[:2]), 2)
        first = frame.query_id.iloc[0]
        update_note(store, first, "Check delivery status, not a validated need.\nInterview next.")
        self.assertEqual(save_evidence(store, frame, [first]), 0)
        self.assertEqual(len(store["items"]), 2)
        self.assertIn("Interview", store["items"][first]["research_note"])
        self.assertEqual(store["items"][first]["original_query"], frame.text.iloc[0])
        self.assertEqual(store["items"][first]["original_intent"], frame.category.iloc[0])
        self.assertEqual(store["items"][first]["source_dataset"], "BANKING77")
        exported = pd.read_csv(StringIO(evidence_csv(store).decode("utf-8-sig")), keep_default_na=False)
        self.assertEqual(len(exported), 2)
        self.assertEqual(exported.query_id.tolist(), frame.query_id[:2].tolist())
        self.assertIn("Interview", exported.research_note.iloc[0])
        self.assertFalse(clear_evidence(store, confirmed=False))
        self.assertEqual(len(store["items"]), 2)
        self.assertTrue(remove_evidence(store, first))
        self.assertFalse(remove_evidence(store, first))
        self.assertTrue(clear_evidence(store, confirmed=True))
        self.assertTrue(evidence_frame(store).empty)


class ExplorerPageTests(unittest.TestCase):
    def app(self):
        return AppTest.from_file(str(APP), default_timeout=60).run().switch_page("pages/customer_explorer.py").run()

    def test_initial_page_uses_banking_only_and_table_default(self):
        with patch("services.data_loading.load_dataset", wraps=load_dataset) as loader:
            app = self.app()
        # Entrypoint runs Overview once, then this page loads only BANKING77.
        self.assertEqual(loader.call_args_list[-1].args, ("banking77",))
        self.assertEqual(len(app.exception), 0)
        self.assertEqual([metric.value for metric in app.metric], ["10,003", "77", "9", "0"])
        self.assertEqual([tab.label for tab in app.tabs], ["Customer Explorer", "Intent Analysis", "Saved Evidence"])
        self.assertEqual(app.radio(key="ce_view").value, "Table View")
        self.assertEqual(len(app.data_editor[0].value), 10)
        self.assertTrue(any("not market demand" in item.value for item in app.caption))

    def test_search_clear_empty_and_reset(self):
        frame = load_banking77_cleaned()
        app = self.app()
        app.text_input(key="ce_search").set_value("REFUND").run()
        self.assertEqual(app.metric[0].value, f"{len(filter_queries(frame, 'REFUND')):,}")
        next(button for button in app.button if button.label == "Clear search").click().run()
        self.assertEqual(app.metric[0].value, "10,003")
        app.text_input(key="ce_search").set_value("[no such literal text]").run()
        self.assertEqual(app.metric[0].value, "0")
        self.assertTrue(any("No queries match" in item.value for item in app.info))
        next(button for button in app.button if button.label == "Reset Filters").click().run()
        self.assertEqual(app.metric[0].value, "10,003")

    def test_cascading_filters_length_and_reset(self):
        frame = load_banking77_cleaned()
        app = self.app()
        app.multiselect(key="ce_intents").set_value(["card_arrival"]).run()
        self.assertEqual(app.metric[0].value, str(frame.category.eq("card_arrival").sum()))
        app.multiselect(key="ce_categories").set_value(["Refunds and reversals"]).run()
        self.assertEqual(app.multiselect(key="ce_intents").value, [])
        self.assertEqual(app.metric[2].value, "1")
        app.selectbox(key="ce_length").select(LENGTH_OPTIONS[3]).run()
        expected = filter_queries(frame, categories=["Refunds and reversals"], length=LENGTH_OPTIONS[3])
        self.assertEqual(app.metric[0].value, str(len(expected)))
        next(button for button in app.button if button.label == "Reset Filters").click().run()
        self.assertEqual(app.multiselect(key="ce_categories").value, [])
        self.assertEqual(app.metric[0].value, "10,003")

    def test_pagination_card_table_switching_keeps_selection(self):
        app = self.app()
        ids = app.data_editor[0].value["Query ID"].tolist()
        app.session_state.ce_selected_ids = ids[:2]
        app.get("pagination")[0].set_value(2).run()
        self.assertEqual(len(app.data_editor[0].value), 10)
        self.assertFalse(set(ids) & set(app.data_editor[0].value["Query ID"]))
        app.radio(key="ce_view").set_value("Card View").run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.session_state.ce_selected_ids, ids[:2])
        app.radio(key="ce_view").set_value("Table View").run()
        app.get("pagination")[0].set_value(1).run()
        self.assertEqual(app.data_editor[0].value.Select.sum(), 2)
        app.selectbox(key="ce_page_size").select(25).run()
        self.assertEqual(len(app.data_editor[0].value), 25)

    def test_bulk_save_duplicate_prevention_and_cross_page_persistence(self):
        app = self.app()
        ids = load_banking77_cleaned().query_id.head(2).tolist()
        app.session_state.ce_selected_ids = ids
        app.run()
        app.button(key="ce_save_selected").click().run()
        self.assertEqual(app.metric[3].value, "2")
        app.session_state.ce_selected_ids = ids
        app.run().button(key="ce_save_selected").click().run()
        self.assertEqual(app.metric[3].value, "2")
        app.text_input(key="ce_search").set_value("no-match-all-evidence-persists").run()
        self.assertEqual(app.metric[3].value, "2")
        app.switch_page("pages/dashboard.py").run()
        self.assertEqual(app.title[0].value, "Overview")
        self.assertEqual(app.metric[0].value, "21,694")
        app.switch_page("pages/customer_explorer.py").run()
        self.assertEqual(app.metric[3].value, "2")
        self.assertEqual(set(app.session_state[STATE_KEY]["items"]), set(ids))

    def test_individual_save_note_remove_and_confirmed_clear(self):
        app = self.app()
        save_button = next(button for button in app.button if button.key and button.key.startswith("ce_drill_save_"))
        save_button.click().run()
        self.assertEqual(app.metric[3].value, "1")
        query_id = next(iter(app.session_state[STATE_KEY]["items"]))
        app.button(key="ce_saved_button").click().run()
        self.assertEqual(app.session_state.ce_tab, "Saved Evidence")
        app.text_area(key="ce_note_" + query_id).set_value("Investigate this wording in interviews.").run()
        self.assertEqual(app.session_state[STATE_KEY]["items"][query_id]["research_note"], "Investigate this wording in interviews.")
        app.button(key="ce_saved_remove_" + query_id).click().run()
        self.assertEqual(app.metric[3].value, "0")
        next(button for button in app.button if button.key and button.key.startswith("ce_drill_save_")).click().run()
        self.assertTrue(app.button(key="ce_clear_all").disabled)
        app.checkbox(key="ce_confirm_clear").check().run()
        app.button(key="ce_clear_all").click().run()
        self.assertEqual(app.metric[3].value, "0")
        self.assertTrue(any("No evidence saved yet" in item.value for item in app.info))

    def test_same_intent_action_and_comparison(self):
        app = self.app()
        first = load_banking77_cleaned().iloc[0]
        app.selectbox(key="ce_detail").select(first.query_id).run()
        self.assertTrue(any(item.value == "Query Detail" for item in app.subheader))
        app.button(key="ce_same_intent").click().run()
        self.assertEqual(app.multiselect(key="ce_intents").value, [first.category])
        self.assertEqual(app.metric[1].value, "1")
        next(button for button in app.button if button.label == "Reset Filters").click().run()
        app.session_state.ce_tab = "Intent Analysis"
        app.run()
        app.selectbox(key="ce_compare_a").select("card_arrival").run()
        app.selectbox(key="ce_compare_b").select("card_delivery_estimate").run()
        self.assertEqual(len(app.exception), 0)
        app.selectbox(key="ce_intent_scope").select("All Intents").run()
        self.assertEqual(len(app.exception), 0)


if __name__ == "__main__":
    unittest.main()
