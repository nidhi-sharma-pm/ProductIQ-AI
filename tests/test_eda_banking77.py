"""BANKING77 EDA edge cases using fictional local fixtures only."""

from local_fixture_mode import setUpModule, tearDownModule

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from services.eda import fingerprint, load_data
from services.eda_banking77 import (
    analyze_banking,
    duplicate_stats,
    normalized_query,
    render_report,
    summarize_cfpb,
    taxonomy,
    term_frequencies,
    tokens,
)


class BankingEdaTests(unittest.TestCase):
    def test_duplicate_levels_conflicts_missing_and_unknown_intent(self):
        records = [
            ("Has my top up gone through?", "pending_top_up"),
            ("Has my top-up gone through?", "top_up_reverted"),
            ("  HELLO card  ", "card_arrival"),
            ("hello card", "card_arrival"),
            ("Has my top up gone through?", "pending_top_up"),
            ("", ""),
            ("A fictional custom request", "new_intent"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fictional.csv"
            pd.DataFrame(records, columns=["text", "category"]).to_csv(path, index=False)
            before = fingerprint(path)
            raw, frame, types = load_data(path)
            stats = analyze_banking(raw, frame, types)
            self.assertEqual(stats["rows"], 7)
            self.assertEqual(stats["missing"]["text"], 1)
            self.assertEqual(stats["missing"]["category"], 1)
            self.assertEqual(stats["counts"]["Count"].sum(), 6)
            self.assertEqual(stats["duplicate_records"], 1)
            self.assertEqual(stats["normalized_duplicate_records"], 2)
            self.assertEqual(stats["exact_duplicates"]["extra_rows"], 1)
            self.assertEqual(stats["normalized_duplicates"]["groups"], 2)
            self.assertEqual(stats["normalized_duplicates"]["conflicts"], 0)
            self.assertEqual(stats["lexical_duplicates"]["extra_rows"], 3)
            self.assertEqual(stats["lexical_duplicates"]["conflicts"], 1)
            self.assertEqual(stats["groups"].sum(), 7)
            self.assertEqual(stats["unmapped"], ["new_intent"])
            self.assertEqual(fingerprint(path), before)

    def test_exact_conflicts_ignore_missing_labels(self):
        keys = pd.Series(["same", "same", "same", "other", "other"], dtype="string")
        labels = pd.Series(["a", "b", pd.NA, "a", pd.NA], dtype="string")
        result = duplicate_stats(keys, labels)
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(result["conflict_keys"], ["same"])
        self.assertEqual(result["extra_rows"], 3)

    def test_tokenization_and_contiguous_phrase_coverage(self):
        self.assertEqual(normalized_query("  ＣＡＲＤ\n  payment "), "card payment")
        self.assertEqual(tokens("Can't top-up café cards."), ["can't", "top", "up", "café", "cards"])
        occurrences, documents = term_frequencies([
            ["card", "and", "refund", "top", "up", "top", "up"],
            ["top", "up", "card"],
        ], size=2)
        self.assertNotIn("card refund", occurrences)
        self.assertEqual(occurrences["top up"], 3)
        self.assertEqual(documents["top up"], 2)

    def test_taxonomy_has_one_proposed_group_per_original_label(self):
        mapping = taxonomy()
        self.assertEqual(len(mapping), 77)
        self.assertEqual(mapping["Refund_not_showing_up"], "Refunds and reversals")
        self.assertEqual(mapping["reverted_card_payment?"], "Refunds and reversals")

    def test_report_small_input_no_narratives_and_no_source_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            banking_path = Path(directory) / "train.csv"
            cfpb_path = Path(directory) / "complaints.csv"
            pd.DataFrame({"text": ["A fictional card question", "Another fictional card question"],
                          "category": ["card_arrival", "card_arrival"]}).to_csv(banking_path, index=False)
            pd.DataFrame({"Company": ["Fictional Company"], "Issue": ["Fictional issue"],
                          "Date received": ["2026-01-01"], "Product": ["Fictional product"]}).to_csv(cfpb_path, index=False)
            hashes = {path.resolve(): fingerprint(path) for path in (banking_path, cfpb_path)}
            raw, frame, types = load_data(banking_path)
            stats = analyze_banking(raw, frame, types)
            _, cfpb_frame, _ = load_data(cfpb_path)
            summary = summarize_cfpb(cfpb_frame)
            before = frame.copy(deep=True)
            report = render_report(stats, summary, banking_path, cfpb_path, hashes, "2026-01-02T00:00:00Z")
            pd.testing.assert_frame_equal(frame, before)
            self.assertIn("not actual market demand", report)
            self.assertIn("not original labels", report)
            self.assertIn("narrative column absent", report)
            self.assertIn("Counts are exactly uniform.", report)
            self.assertEqual(stats["normalized_entropy"], 1.0)
            for path in (banking_path, cfpb_path):
                self.assertEqual(fingerprint(path), hashes[path.resolve()])

    def test_empty_or_invalid_schema_fail_clearly(self):
        empty = pd.DataFrame(columns=["text", "category"])
        with self.assertRaisesRegex(ValueError, "no rows"):
            analyze_banking(empty, empty, {})
        with self.assertRaisesRegex(ValueError, "must contain"):
            analyze_banking(pd.DataFrame(), pd.DataFrame(), {})


if __name__ == "__main__":
    unittest.main()
