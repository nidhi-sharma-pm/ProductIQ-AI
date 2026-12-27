"""Preprocessing checks use fictional fixtures; original customer data is read-only."""

from local_fixture_mode import setUpModule, tearDownModule

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from services.eda import fingerprint
from services.intent_mapping import intent_mapping
from services.preprocessing import (
    clean_banking77, clean_cfpb, ensure_safe_paths, git_exclusion,
    load_banking77_cleaned, load_cfpb_cleaned, read_source, run_pipeline, validate_outputs,
)


def cfpb_fixture():
    base = {
        "Date received": "2026-01-01T00:30:00+02:00", "Product": "  Credit   card\t",
        "Sub-product": "General-purpose card", "Issue": "  Purchase  problem ",
        "Sub-issue": "None", "Company public response": "None", "Company": " Fictional Bank ",
        "State": "", "ZIP code": "00123", "Tags": "None", "Submitted via": " Web ",
        "Date sent to company": "2026-01-01T02:00:00+02:00",
        "Company response to consumer": " Closed with explanation ", "Timely response?": " YES ",
        "Complaint ID": "00001", "Narrative note": "  Don't change  this!\n",
    }
    records = [base,
               dict(base, **{"Complaint ID": "00002", "Date received": "2026-01-15T10:00:00Z",
                             "Date sent to company": "2026-01-16T10:00:00Z", "Sub-issue": "Unspecified",
                             "State": "Unknown", "ZIP code": "12XXX", "Timely response?": "no",
                             "Company response to consumer": "In progress", "Narrative note": "None"}),
               dict(base, **{"Complaint ID": "00003", "Date received": "2026-02-05T10:00:00Z",
                             "Date sent to company": "2026-02-06T10:00:00Z", "Sub-issue": "Fees", "State": "NY",
                             "ZIP code": "None", "Timely response?": "Maybe",
                             "Company response to consumer": "New response code", "Narrative note": ""}),
               dict(base, **{"Complaint ID": "00004", "Date received": "not-a-date",
                             "Date sent to company": "None", "Timely response?": "None",
                             "Company response to consumer": "None"})]
    return pd.DataFrame(records, dtype="string")


def banking_fixture():
    return pd.DataFrame([
        ("  I can't top-up €20! \n", "pending_top_up"),
        ("i can't top-up €20!", "pending_top_up"),
        ("Has my top up gone through?", "pending_top_up"),
        ("Has my top-up gone through?", "top_up_reverted"),
        ("  I can't top-up €20! \n", "pending_top_up"),
        ("", ""), ("None", "new_intent"), (" \t ", ""),
    ], columns=["text", "category"], dtype="string")


class CfpbPreprocessingTests(unittest.TestCase):
    def test_records_columns_whitespace_and_identifiers(self):
        source = cfpb_fixture()
        before = source.copy(deep=True)
        result = clean_cfpb(source)
        pd.testing.assert_frame_equal(source, before)
        self.assertEqual(len(result), 4)
        self.assertEqual(result["complaint_id"].tolist(), ["00001", "00002", "00003", "00004"])
        self.assertEqual(result.loc[0, "zip_code"], "00123")
        self.assertEqual(result.loc[1, "zip_code"], "12XXX")
        self.assertTrue(pd.isna(result.loc[2, "zip_code"]))
        self.assertEqual(str(result["complaint_id"].dtype), "string")
        self.assertEqual(str(result["zip_code"].dtype), "string")
        self.assertEqual(result.loc[0, "product"], "Credit card")
        self.assertEqual(result.loc[0, "issue"], "Purchase problem")
        self.assertEqual(result.loc[0, "narrative_note"], source.loc[0, "Narrative note"])

    def test_missing_values_are_distinct_from_display_labels(self):
        result = clean_cfpb(cfpb_fixture())
        for name, display in (("sub_issue", "Unspecified"), ("state", "Unknown")):
            self.assertTrue(pd.isna(result.loc[0, name]))
            self.assertTrue(result.loc[0, name + "_is_missing"])
            self.assertEqual(result.loc[0, name + "_display"], display)
            self.assertFalse(result.loc[1, name + "_is_missing"])
            self.assertEqual(result.loc[1, name], display)
            self.assertEqual(result.loc[1, name + "_display"], display)
        self.assertTrue(result["tags"].isna().all())
        self.assertTrue(result["company_public_response"].isna().all())

    def test_utc_features_invalid_dates_and_boundary_months(self):
        result = clean_cfpb(cfpb_fixture())
        self.assertEqual(result.loc[0, "date_received"], pd.Timestamp("2025-12-31T22:30:00Z"))
        self.assertEqual(result.loc[0, "date_received_original"], "2026-01-01T00:30:00+02:00")
        self.assertEqual(result.loc[0, "year"], 2025)
        self.assertEqual(result.loc[0, "month"], 12)
        self.assertEqual(result.loc[0, "year_month"], "2025-12")
        self.assertEqual(result.loc[0, "quarter"], 4)
        self.assertEqual(result.loc[0, "day_of_week"], "Wednesday")
        self.assertEqual(result["is_potentially_incomplete_month"].iloc[:3].tolist(), [True, False, True])
        self.assertTrue(pd.isna(result.loc[3, "is_potentially_incomplete_month"]))
        self.assertTrue(result.loc[3, "date_received_is_invalid"])
        self.assertFalse(result.loc[3, "date_sent_to_company_is_invalid"])
        self.assertTrue(pd.isna(result.loc[3, "year"]))
        self.assertEqual(result.loc[3, "date_received_original"], "not-a-date")

    def test_response_unknown_is_not_false_or_closed(self):
        result = clean_cfpb(cfpb_fixture())
        self.assertEqual(result["timely_response_standardized"].tolist(), ["yes", "no", "unknown", "unknown"])
        self.assertTrue(result.loc[0, "timely_response_is_timely"])
        self.assertFalse(result.loc[1, "timely_response_is_timely"])
        self.assertTrue(pd.isna(result.loc[2, "timely_response_is_timely"]))
        self.assertTrue(pd.isna(result.loc[3, "timely_response_is_timely"]))
        self.assertEqual(result["timely_response_needs_review"].tolist(), [False, False, True, False])
        self.assertEqual(result["complaint_status"].tolist(), ["closed", "in_progress", "unknown", "unknown"])
        self.assertTrue(result.loc[2, "complaint_status_needs_review"])
        self.assertFalse(result.loc[3, "complaint_status_needs_review"])

    def test_single_month_and_all_missing_dates(self):
        source = cfpb_fixture().iloc[[1]].copy()
        self.assertTrue(clean_cfpb(source)["is_potentially_incomplete_month"].all())
        source["Date received"] = "None"
        result = clean_cfpb(source)
        self.assertTrue(result["year_month"].isna().all())
        self.assertTrue(result["is_potentially_incomplete_month"].isna().all())

    def test_colliding_column_names_fail(self):
        source = cfpb_fixture()
        source["Complaint-ID"] = source["Complaint ID"]
        with self.assertRaisesRegex(ValueError, "collide"):
            clean_cfpb(source)


class BankingPreprocessingTests(unittest.TestCase):
    def test_originals_and_meaningful_punctuation_are_preserved(self):
        source = banking_fixture()
        before = source.copy(deep=True)
        result = clean_banking77(source)
        pd.testing.assert_frame_equal(source, before)
        pd.testing.assert_frame_equal(result[["text", "category"]], source)
        self.assertEqual(result.loc[0, "text_cleaned"], "I can't top-up €20!")
        self.assertEqual(result.loc[0, "word_count"], 5)
        self.assertEqual(result.loc[0, "character_count"], len("I can't top-up €20!"))
        self.assertEqual(result.loc[6, "text_cleaned"], "None")
        self.assertFalse(result.loc[6, "text_is_missing"])
        self.assertTrue(result.loc[5, "text_is_missing"])
        self.assertTrue(pd.isna(result.loc[5, "character_count"]))

    def test_duplicate_and_potential_conflict_flags_include_all_members(self):
        result = clean_banking77(banking_fixture())
        self.assertEqual(result.index[result["is_normalized_duplicate"]].tolist(), [0, 1, 4])
        self.assertEqual(result.loc[[0, 1, 4], "normalized_duplicate_count"].tolist(), [3, 3, 3])
        self.assertFalse(result["is_normalized_label_conflict"].any())
        self.assertEqual(result.index[result["is_potential_label_conflict"]].tolist(), [2, 3])
        self.assertNotEqual(result.loc[2, "text_normalized"], result.loc[3, "text_normalized"])
        self.assertEqual(result.loc[2, "text_review_normalized"], result.loc[3, "text_review_normalized"])
        self.assertFalse(result.loc[[5, 7], "is_normalized_duplicate"].any())
        self.assertEqual(result.loc[[5, 7], "normalized_duplicate_count"].tolist(), [0, 0])
        self.assertTrue(result.loc[[5, 7], "normalized_group_id"].isna().all())

    def test_exact_query_conflicts_and_unknown_mapping_are_flagged(self):
        source = pd.DataFrame({"text": ["A query", "A query"], "category": ["card_arrival", "new_label"]}, dtype="string")
        result = clean_banking77(source)
        self.assertTrue(result["is_normalized_label_conflict"].all())
        self.assertTrue(result["is_potential_label_conflict"].all())
        self.assertEqual(result.loc[1, "business_category"], "Unmapped / review")
        self.assertTrue(result.loc[1, "business_category_needs_review"])
        self.assertEqual(result["category"].tolist(), ["card_arrival", "new_label"])

    def test_stable_unique_query_ids_on_reruns_and_row_reordering(self):
        source = banking_fixture()
        first = clean_banking77(source)
        second = clean_banking77(source)
        reordered = clean_banking77(source.iloc[::-1].reset_index(drop=True))
        self.assertTrue(first["query_id"].is_unique)
        pd.testing.assert_series_equal(first["query_id"], second["query_id"])
        self.assertEqual(set(first["query_id"]), set(reordered["query_id"]))
        original_unique = first.drop_duplicates(["text", "category"], keep=False).set_index(["text", "category"])["query_id"].sort_index()
        reordered_unique = reordered.drop_duplicates(["text", "category"], keep=False).set_index(["text", "category"])["query_id"].sort_index()
        pd.testing.assert_series_equal(original_unique, reordered_unique)
        self.assertNotEqual(first.loc[0, "query_id"], first.loc[4, "query_id"])

    def test_separate_mapping_preserves_all_77_labels(self):
        mapping = intent_mapping()
        source = pd.DataFrame({"text": ["Fictional query"] * len(mapping), "category": list(mapping)}, dtype="string")
        result = clean_banking77(source)
        self.assertEqual(len(mapping), 77)
        self.assertEqual(set(result["category"]), set(mapping))
        self.assertFalse(result["business_category_needs_review"].any())
        self.assertEqual(result.loc[result["category"].eq("Refund_not_showing_up"), "intent_display"].iloc[0], "Refund Not Showing Up")
        self.assertEqual(result.loc[result["category"].eq("change_pin"), "intent_display"].iloc[0], "Change PIN")


class PipelineTests(unittest.TestCase):
    def test_round_trips_reruns_and_raw_file_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cfpb_source, banking_source = root / "cfpb.csv", root / "train.csv"
            cfpb_fixture().to_csv(cfpb_source, index=False)
            banking_raw = banking_fixture().replace({"category": {"new_intent": "card_arrival"}})
            banking_raw.to_csv(banking_source, index=False)
            before = {path: fingerprint(path) for path in (cfpb_source, banking_source)}
            outputs = [root / "processed/cfpb.csv", root / "processed/banking.csv", root / "docs/report.md", root / "docs/mapping.md"]
            kwargs = dict(cfpb_source=cfpb_source, banking_source=banking_source, cfpb_output=outputs[0], banking_output=outputs[1],
                          report_output=outputs[2], mapping_output=outputs[3], expected_cfpb=4, expected_banking=8, expected_intents=3, verify_git=False)
            first = run_pipeline(**kwargs)
            pd.testing.assert_frame_equal(first["cfpb"], load_cfpb_cleaned(outputs[0]), check_dtype=False)
            pd.testing.assert_frame_equal(first["banking77"], load_banking77_cleaned(outputs[1]), check_dtype=False)
            processed_hashes = [fingerprint(path) for path in outputs[:2]]
            run_pipeline(**kwargs)
            self.assertEqual(processed_hashes, [fingerprint(path) for path in outputs[:2]])
            for path, digest in before.items():
                self.assertEqual(fingerprint(path), digest)
            self.assertTrue(outputs[2].is_file())
            self.assertIn("not a label supplied by BANKING77", outputs[3].read_text())

    def test_validation_fails_on_row_loss_duplicate_ids_or_changed_originals(self):
        cfpb_source, banking_source = cfpb_fixture(), banking_fixture().iloc[:5].copy()
        cfpb, banking = clean_cfpb(cfpb_source), clean_banking77(banking_source)
        kwargs = dict(expected_cfpb=4, expected_banking=5, expected_intents=2)
        validate_outputs(cfpb_source, cfpb, banking_source, banking, **kwargs)
        with self.assertRaisesRegex(ValueError, "retain"):
            validate_outputs(cfpb_source, cfpb.iloc[:-1], banking_source, banking, **kwargs)
        bad = cfpb.copy()
        bad.loc[1, "complaint_id"] = bad.loc[0, "complaint_id"]
        with self.assertRaisesRegex(ValueError, "unique"):
            validate_outputs(cfpb_source, bad, banking_source, banking, **kwargs)
        bad = banking.copy()
        bad.loc[0, "text"] = "Changed original!"
        with self.assertRaises(AssertionError):
            validate_outputs(cfpb_source, cfpb, banking_source, bad, **kwargs)

    def test_raw_path_aliases_are_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory) / "raw.csv"
            raw.write_text("a,b\n1,2\n")
            with self.assertRaisesRegex(ValueError, "overwrite"):
                ensure_safe_paths([raw], [raw])
            alias = Path(directory) / "alias.csv"
            alias.symlink_to(raw)
            with self.assertRaisesRegex(ValueError, "overwrite"):
                ensure_safe_paths([raw], [alias])

    def test_actual_processed_paths_are_git_ignored_and_untracked(self):
        from services.preprocessing import CFPB_OUTPUT, BANKING_OUTPUT
        results = git_exclusion([CFPB_OUTPUT, BANKING_OUTPUT])
        self.assertTrue(all(value["ignored"] and not value["tracked"] for value in results.values()))


if __name__ == "__main__":
    unittest.main()
