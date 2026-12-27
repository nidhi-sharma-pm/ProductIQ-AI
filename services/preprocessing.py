"""Local, row-preserving CFPB and BANKING77 preprocessing.

Run: uv run python -m services.preprocessing
No network calls, model calls, row deletion, or cross-dataset joins.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import pandas as pd

from services.eda import ROOT, fingerprint, markdown_table
from services.eda_banking77 import normalized_query, token_key, tokens
from services.intent_mapping import MAPPING_VERSION, intent_mapping


CFPB_SOURCE = ROOT / "data/raw/customer_complaints.csv"
BANKING_SOURCE = ROOT / "data/raw/train.csv"
CFPB_OUTPUT = ROOT / "data/processed/cfpb_cleaned.csv"
BANKING_OUTPUT = ROOT / "data/processed/banking77_cleaned.csv"
REPORT_OUTPUT = ROOT / "docs/data_cleaning_report.md"
MAPPING_DOC = ROOT / "docs/banking77_intent_mapping.md"
MISSING_MARKERS = {"", "None", "NULL", "null", "NaN", "nan", "NA", "N/A", "n/a", "<NA>", "#N/A"}
CFPB_DATES = ("date_received", "date_sent_to_company")
CFPB_CATEGORIES = (
    "product", "sub_product", "issue", "sub_issue", "company_public_response", "company",
    "state", "tags", "submitted_via", "company_response_to_consumer", "timely_response",
)
CFPB_INTS = ("year", "month", "quarter")
CFPB_BOOLS = (
    "date_received_is_invalid", "date_sent_to_company_is_invalid", "sub_issue_is_missing",
    "state_is_missing", "timely_response_is_timely", "timely_response_needs_review",
    "complaint_status_needs_review", "is_potentially_incomplete_month",
)
BANKING_INTS = (
    "source_row_number", "original_character_count", "character_count", "word_count",
    "normalized_duplicate_count", "review_duplicate_count",
)
BANKING_BOOLS = (
    "text_is_missing", "category_is_missing", "is_normalized_duplicate",
    "is_normalized_label_conflict", "is_review_duplicate", "is_potential_label_conflict",
    "business_category_needs_review",
)
CFPB_ADDED = {
    "date_received_original", "date_sent_to_company_original", *CFPB_INTS, *CFPB_BOOLS,
    "year_month", "day_of_week", "sub_issue_display", "state_display",
    "timely_response_standardized", "company_response_standardized", "complaint_status",
}
BANKING_ADDED = {
    *BANKING_INTS, *BANKING_BOOLS, "query_id", "text_cleaned", "intent_display",
    "text_normalized", "text_review_normalized", "normalized_group_id", "review_group_id",
    "business_category", "business_category_mapping_version",
}
CLOSED_RESPONSES = {
    "closed", "closed_with_explanation", "closed_with_monetary_relief",
    "closed_with_non_monetary_relief", "closed_with_relief", "closed_without_relief",
}


def read_source(path):
    """Read every CSV cell as text, preserving leading zeros and literal markers."""
    return pd.read_csv(path, dtype="string", na_filter=False, encoding="utf-8")


def snake_case(name):
    result = re.sub(r"[^a-z0-9]+", "_", str(name).casefold()).strip("_")
    if not result:
        raise ValueError(f"Cannot create a column name from {name!r}.")
    if result[0].isdigit():
        result = "column_" + result
    return result


def missing_text(series):
    """CFPB's literal missing markers become real nulls, never display labels."""
    trimmed = series.astype("string").str.strip()
    return trimmed.mask(trimmed.isin(MISSING_MARKERS), pd.NA)


def blank_mask(series):
    # In BANKING77, the literal word 'None' can be meaningful query text.
    return (series.isna() | series.astype("string").str.strip().eq("")).fillna(True)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def clean_cfpb(source):
    """Keep source row order and columns; add UTC dates and display/review fields."""
    renamed = [snake_case(name) for name in source.columns]
    require(len(set(renamed)) == len(renamed), "CFPB headers collide after snake_case conversion.")
    require(not (set(renamed) & CFPB_ADDED), "CFPB input already contains reserved derived columns.")
    frame = source.astype("string").copy(deep=True).reset_index(drop=True)
    frame.columns = renamed
    required = {*CFPB_DATES, "complaint_id", "zip_code", "sub_issue", "state", "timely_response", "company_response_to_consumer"}
    require(required.issubset(frame), f"Missing required CFPB columns: {sorted(required - set(frame.columns))}")
    for name in CFPB_CATEGORIES:
        if name in frame:
            frame[name] = missing_text(frame[name]).str.replace(r"\s+", " ", regex=True)
    for name in ("complaint_id", "zip_code"):
        frame[name] = missing_text(frame[name])
    for name in CFPB_DATES:
        frame[name + "_original"] = frame[name].copy()
        available = missing_text(frame[name])
        parsed = pd.to_datetime(available, format="mixed", utc=True, errors="coerce")
        frame[name + "_is_invalid"] = (available.notna() & parsed.isna()).astype("boolean")
        frame[name] = parsed
    date = frame["date_received"]
    frame["year"] = date.dt.year.astype("Int64")
    frame["month"] = date.dt.month.astype("Int64")
    frame["year_month"] = date.dt.strftime("%Y-%m").astype("string")
    frame["quarter"] = date.dt.quarter.astype("Int64")
    frame["day_of_week"] = date.dt.day_name().astype("string")
    for name, display in (("sub_issue", "Unspecified"), ("state", "Unknown")):
        frame[name + "_is_missing"] = frame[name].isna().astype("boolean")
        frame[name + "_display"] = frame[name].fillna(display)

    timely = frame["timely_response"].str.casefold()
    frame["timely_response_standardized"] = timely.map({"yes": "yes", "no": "no"}).fillna("unknown").astype("string")
    frame["timely_response_is_timely"] = timely.map({"yes": True, "no": False}).astype("boolean")
    frame["timely_response_needs_review"] = (timely.notna() & ~timely.isin(["yes", "no"])).astype("boolean")
    response = frame["company_response_to_consumer"].map(lambda value: snake_case(value) if pd.notna(value) and re.search(r"[a-z0-9]", value, re.I) else pd.NA).astype("string")
    frame["company_response_standardized"] = response
    status = pd.Series("unknown", index=frame.index, dtype="string")
    status.loc[response.isin(CLOSED_RESPONSES)] = "closed"
    status.loc[response.eq("in_progress").fillna(False)] = "in_progress"
    frame["complaint_status"] = status
    frame["complaint_status_needs_review"] = (frame["company_response_to_consumer"].notna() & status.eq("unknown")).astype("boolean")
    boundary = pd.Series(pd.NA, index=frame.index, dtype="boolean")
    months = frame["year_month"].dropna()
    if not months.empty:
        valid = frame["year_month"].notna()
        boundary.loc[valid] = frame.loc[valid, "year_month"].isin([months.min(), months.max()])
    frame["is_potentially_incomplete_month"] = boundary
    return frame


def human_intent(value):
    if pd.isna(value) or not str(value).strip():
        return pd.NA
    words = str(value).replace("_", " ").split()
    return " ".join(word.upper() if word.casefold() in {"atm", "pin"} else word.capitalize() for word in words)


def digest_text(value, prefix):
    return prefix + hashlib.sha256(value.encode("utf-8")).hexdigest()


def group_flags(keys, labels):
    """Missing/empty keys never form duplicate groups; flag all group members."""
    valid = keys.notna() & keys.ne("").fillna(False)
    counts = keys[valid].value_counts()
    sizes = keys.map(counts).fillna(0).astype("Int64")
    pairs = pd.DataFrame({"key": keys[valid], "label": labels[valid]})
    pairs["label"] = pairs["label"].mask(blank_mask(pairs["label"]), pd.NA)
    conflicts = pairs.groupby("key")["label"].nunique().gt(1)
    flags = keys.map(conflicts).fillna(False).astype("boolean")
    return sizes, flags


def clean_banking77(source):
    """Original text/category stay byte-for-byte equal after CSV decoding."""
    require({"text", "category"}.issubset(source), "BANKING77 requires text and category columns.")
    require(not (set(source.columns) & BANKING_ADDED), "BANKING77 input already contains reserved derived columns.")
    frame = source.astype("string").copy(deep=True).reset_index(drop=True)
    frame["source_row_number"] = pd.Series(range(1, len(frame) + 1), dtype="Int64")
    frame["text_is_missing"] = blank_mask(frame["text"]).astype("boolean")
    frame["category_is_missing"] = blank_mask(frame["category"]).astype("boolean")
    frame["text_cleaned"] = frame["text"].str.replace(r"\s+", " ", regex=True).str.strip().mask(frame["text_is_missing"], pd.NA)
    frame["intent_display"] = frame["category"].map(human_intent).astype("string")
    frame["original_character_count"] = frame["text"].str.len().astype("Int64")
    frame["character_count"] = frame["text_cleaned"].str.len().astype("Int64")
    frame["word_count"] = frame["text_cleaned"].map(lambda value: len(tokens(value)) if pd.notna(value) else pd.NA).astype("Int64")
    frame["text_normalized"] = frame["text_cleaned"].map(lambda value: normalized_query(value) if pd.notna(value) else pd.NA).astype("string")
    frame["text_review_normalized"] = frame["text_cleaned"].map(lambda value: token_key(value) if pd.notna(value) else pd.NA).astype("string").replace("", pd.NA)

    # Original content plus label identifies a version of a labeled query.
    # Exact duplicate records get deterministic occurrence suffixes, so none vanish.
    payloads = pd.Series([
        json.dumps([None if pd.isna(text) else text, None if pd.isna(label) else label], ensure_ascii=False, separators=(",", ":"))
        for text, label in zip(frame["text"], frame["category"])
    ], index=frame.index, dtype="string")
    occurrence = payloads.groupby(payloads, sort=False).cumcount() + 1
    frame["query_id"] = (payloads.map(lambda value: digest_text(value, "b77_")) + "_" + occurrence.astype("string")).astype("string")
    for key, prefix in (("text_normalized", "normalized"), ("text_review_normalized", "review")):
        sizes, conflicts = group_flags(frame[key], frame["category"])
        frame[prefix + "_group_id"] = frame[key].map(lambda value: digest_text(value, prefix + "_") if pd.notna(value) else pd.NA).astype("string")
        frame[prefix + "_duplicate_count"] = sizes
        frame["is_" + prefix + "_duplicate"] = sizes.gt(1).astype("boolean")
        if prefix == "normalized":
            frame["is_normalized_label_conflict"] = conflicts
        else:
            frame["is_potential_label_conflict"] = (conflicts | frame["is_normalized_label_conflict"]).astype("boolean")
    mapping = intent_mapping()
    frame["business_category"] = frame["category"].map(mapping).fillna("Unmapped / review").astype("string")
    frame["business_category_needs_review"] = (~frame["category"].isin(mapping)).astype("boolean")
    frame["business_category_mapping_version"] = pd.Series(MAPPING_VERSION, index=frame.index, dtype="string")
    return frame


def restore_processed_types(path, original_columns, integers, booleans, dates=(), preserve_extra_cfpb=False):
    """CSV stores text, not a schema. Explicit loaders restore safe Pandas types."""
    frame = read_source(path)
    if preserve_extra_cfpb:
        known = CFPB_ADDED | set(CFPB_CATEGORIES) | {*CFPB_DATES, "complaint_id", "zip_code"}
        original_columns = original_columns | (set(frame.columns) - known)
    for name in frame:
        if name not in original_columns:
            frame[name] = frame[name].replace("", pd.NA)
    for name in integers:
        frame[name] = pd.to_numeric(frame[name], errors="raise").astype("Int64")
    for name in booleans:
        require(frame[name].dropna().isin(["True", "False"]).all(), f"Invalid boolean serialization in {name}.")
        frame[name] = frame[name].map({"True": True, "False": False}).astype("boolean")
    for name in dates:
        frame[name] = pd.to_datetime(frame[name], format="mixed", utc=True, errors="raise")
    return frame


def load_cfpb_cleaned(path=CFPB_OUTPUT):
    return restore_processed_types(path, {name + "_original" for name in CFPB_DATES}, CFPB_INTS, CFPB_BOOLS, CFPB_DATES, preserve_extra_cfpb=True)


def load_banking77_cleaned(path=BANKING_OUTPUT):
    return restore_processed_types(path, {"text", "category"}, BANKING_INTS, BANKING_BOOLS)


def validate_outputs(cfpb_raw, cfpb, banking_raw, banking, expected_cfpb=21694, expected_banking=10003, expected_intents=77):
    """Raise explicit exceptions (not removable Python assertions) on data loss."""
    require(len(cfpb_raw) == len(cfpb) == expected_cfpb, f"CFPB must retain {expected_cfpb:,} rows.")
    require(len(banking_raw) == len(banking) == expected_banking, f"BANKING77 must retain {expected_banking:,} rows.")
    require({snake_case(name) for name in cfpb_raw}.issubset(cfpb), "CFPB source columns were lost.")
    require(set(banking_raw).issubset(banking), "BANKING77 source columns were lost.")
    require(cfpb["complaint_id"].notna().all() and cfpb["complaint_id"].is_unique, "CFPB complaint IDs must be present and unique.")
    for name in ("complaint_id", "zip_code"):
        require(isinstance(cfpb[name].dtype, pd.StringDtype), f"{name} must remain a string.")
    # Reconcile every source column in its original row order.
    source = cfpb_raw.astype("string").reset_index(drop=True)
    for name in source:
        target = snake_case(name)
        if target in CFPB_DATES:
            pd.testing.assert_series_equal(source[name], cfpb[target + "_original"], check_names=False)
        elif target in CFPB_CATEGORIES or target in {"complaint_id", "zip_code"}:
            expected = missing_text(source[name])
            if target in CFPB_CATEGORIES:
                expected = expected.str.replace(r"\s+", " ", regex=True)
            pd.testing.assert_series_equal(expected, cfpb[target], check_names=False)
        else:
            pd.testing.assert_series_equal(source[name], cfpb[target], check_names=False)
    for name in banking_raw:
        pd.testing.assert_series_equal(banking_raw[name].astype("string").reset_index(drop=True), banking[name], check_names=False)
    original_intents = set(banking_raw.loc[~blank_mask(banking_raw["category"]), "category"])
    require(len(original_intents) == expected_intents, f"Expected {expected_intents} original BANKING77 intents.")
    require(original_intents == set(banking.loc[~banking["category_is_missing"], "category"]), "Original intent labels changed.")
    require(original_intents.issubset(intent_mapping()), "A source intent is missing from the proposed mapping.")
    require(banking["query_id"].notna().all() and banking["query_id"].is_unique, "Query IDs must be unique and present.")
    for name in ("sub_issue", "state"):
        require(cfpb[name].isna().equals(cfpb[name + "_is_missing"].astype(bool)), f"Missing-value flag does not match {name}.")
    return [
        f"CFPB retains {len(cfpb):,} records, every source column, and its row order.",
        f"BANKING77 retains {len(banking):,} records, every original field value, and its row order.",
        f"All {expected_intents} original intent labels are preserved and mapped.",
        "All CFPB complaint IDs and BANKING77 query IDs are present and unique.",
        "CFPB missingness remains separate from display labels; IDs and ZIPs remain strings.",
    ]


def git_exclusion(paths, root=ROOT):
    """Ignoring a path is insufficient if it is already in Git's index."""
    results = {}
    for path in paths:
        ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", str(path)], cwd=root, capture_output=True)
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "--", str(path)], cwd=root, capture_output=True)
        require(ignored.returncode in (0, 1) and tracked.returncode in (0, 1), "Unable to verify Git ignore/index status.")
        results[str(path)] = {"ignored": ignored.returncode == 0, "tracked": tracked.returncode == 0}
    return results


def ensure_safe_paths(inputs, outputs):
    """Reject duplicate destinations, symlinks, and hard links to raw inputs."""
    require(len({path.resolve() for path in outputs}) == len(outputs), "Output paths must be distinct.")
    for output in outputs:
        for source in inputs:
            same = output.resolve() == source.resolve() or (output.exists() and output.samefile(source))
            require(not same, "An output cannot overwrite an original input dataset.")
        for other in outputs:
            if output != other and output.exists() and other.exists():
                require(not output.samefile(other), "Outputs cannot be aliases of one another.")


def mapping_document():
    mapping = intent_mapping()
    return "\n".join([
        "# Proposed BANKING77 business-category mapping", "", f"Mapping version: **{MAPPING_VERSION}**.", "",
        "This is a ProductIQ analytical proposal, not a label supplied by BANKING77. The original `category` "
        "field is never replaced. Each of the 77 original labels has one primary group so counts are additive. "
        "The canonical editable mapping is `services/intent_mapping.py`; this document is generated from it.", "",
        "Choices to review with stakeholders: lost/stolen cards belong to Identity and security; reverted card "
        "payments to Refunds and reversals; supported cards/currencies to Account funding and deposits. "
        "Unknown future labels are flagged as Unmapped / review rather than guessed. No mapping to CFPB "
        "customers, companies, or issue labels is implied.", "",
        markdown_table(["Original intent (unchanged)", "Display label", "Proposed business category"],
                       [(label, human_intent(label), mapping[label]) for label in sorted(mapping)]), "",
    ])


def cleaning_report(cfpb_raw, cfpb, banking_raw, banking, hashes, paths, checks, git_status):
    cfpb_source, banking_source, cfpb_output, banking_output = paths
    duplicates = banking.loc[banking["is_normalized_duplicate"], "normalized_group_id"].nunique()
    review_duplicates = banking.loc[banking["is_review_duplicate"], "review_group_id"].nunique()
    potential = banking.loc[banking["is_potential_label_conflict"], "review_group_id"].nunique()
    boundary = cfpb.loc[cfpb["is_potentially_incomplete_month"].fillna(False), "year_month"].value_counts().sort_index()
    missing_rows = []
    for original in cfpb_raw:
        name = snake_case(original)
        if name in CFPB_CATEGORIES or name in {"complaint_id", "zip_code", *CFPB_DATES}:
            missing_rows.append((original, name, int(missing_text(cfpb_raw[original]).isna().sum()), int(cfpb[name].isna().sum())))
    lines = [
        "# ProductIQ AI — Data cleaning and preprocessing report", "",
        f"Generated (UTC): {datetime.now(timezone.utc).isoformat()}. Pandas: {pd.__version__}.", "",
        "Read before implementation: [CFPB EDA](eda_report.md) and [BANKING77 EDA](eda_banking77_report.md). "
        "This pipeline operates locally. It never joins the datasets, deletes records, calls an external API, "
        "or changes the raw CSVs. No dashboard changes or additional packages were needed.", "",
        "## Before and after", "",
        markdown_table(["Measure", "Before", "After"], [
            ("CFPB rows", f"{len(cfpb_raw):,}", f"{len(cfpb):,}"),
            ("CFPB columns", len(cfpb_raw.columns), f"{len(cfpb.columns)} (all original columns retained under snake_case names, plus derived fields)"),
            ("CFPB distinct non-missing complaint IDs", missing_text(cfpb_raw["Complaint ID"]).nunique(), cfpb["complaint_id"].nunique()),
            ("CFPB missing sub-issues", int(missing_text(cfpb_raw["Sub-issue"]).isna().sum()), f"{cfpb['sub_issue'].isna().sum():,}; separate display = Unspecified"),
            ("CFPB missing states", int(missing_text(cfpb_raw["State"]).isna().sum()), f"{cfpb['state'].isna().sum():,}; separate display = Unknown"),
            ("BANKING77 rows", f"{len(banking_raw):,}", f"{len(banking):,}"),
            ("BANKING77 columns", len(banking_raw.columns), len(banking.columns)),
            ("Original BANKING77 intents", banking_raw["category"].nunique(), banking["category"].nunique()),
            ("BANKING77 original text/category", "Source CSV values", "Identical, including case, punctuation, negations, and line breaks"),
            ("BANKING77 unique stable query IDs", "Absent", banking["query_id"].nunique()),
        ]), "",
        "## CFPB decisions", "",
        "1. **Names:** spaces, hyphens, and question marks in headers become snake_case. For example, "
        "`Date received` becomes `date_received` and `Timely response?` becomes `timely_response`. Header "
        "collisions raise an error instead of overwriting a source column. Every source column and row stays.",
        "2. **Missing values and whitespace:** all CSV cells are initially read as strings. CFPB's literal "
        "missing markers become Pandas nulls; categorical fields lose surrounding/repeated whitespace. "
        "Free-text or additional unrecognized source columns are not rewritten. No category case, territory "
        "name, or masked ZIP is guessed or corrected. The raw file remains the exact-value reference.",
        "3. **Dates:** `date_received` and `date_sent_to_company` are UTC datetimes in memory. "
        "`*_original` stores the exact source date text. Unparseable non-missing dates become NaT and get "
        "`*_is_invalid = True`; missing dates are not falsely classified as invalid. No rows are dropped.",
        "4. **Calendar fields:** `year`, `month` (1–12), `year_month` (YYYY-MM), `quarter` (1–4), and "
        "`day_of_week` (English day name) all use the received date after UTC conversion. Missing/invalid "
        "dates leave these fields missing rather than inventing a date.",
        "5. **Display values:** `sub_issue_display` uses Unspecified and `state_display` uses Unknown only "
        "where their source fields are null. `sub_issue` and `state` remain null, with explicit `*_is_missing` "
        "flags. A genuine source label Unspecified or Unknown is distinguishable by its False missing flag.",
        "6. **Identifiers:** `complaint_id` and `zip_code` stay strings. Leading zeros and privacy masking "
        "remain intact. Missing ZIPs stay null rather than becoming invented addresses.",
        "7. **Responses:** `timely_response_standardized` is yes/no/unknown. `timely_response_is_timely` "
        "is nullable True/False; unknown is null, never automatically False. A non-missing unrecognized "
        "value sets `timely_response_needs_review`. `company_response_standardized` provides a consistent "
        "response code while the source response column remains available. `complaint_status` maps "
        "recognized Closed variants to closed, In progress to in_progress, and missing/unrecognized "
        "values to unknown. Non-missing unknown statuses are flagged for review. Closed does not mean satisfied.",
        "8. **Boundary months:** every row in the first or last observed received month is flagged in "
        "`is_potentially_incomplete_month`. Even a full-looking endpoint month is conservatively flagged "
        "because date coverage alone cannot prove completeness. Missing dates get an unknown/null flag. "
        "A single-month dataset flags that entire month; interior months are not certified complete.", "",
        "Explicit CFPB missing markers after surrounding whitespace is trimmed: " + ", ".join(f"`{value}`" if value else "empty string" for value in sorted(MISSING_MARKERS)) + ".", "",
        "### Missing values retained", "",
        markdown_table(["Original column", "Processed column", "Missing before", "Missing after"], missing_rows), "",
        "Date null counts can increase only if a malformed non-missing date is found; its original text and "
        "invalid-date flag remain available. Display fields do not count as recovered data.", "",
        "### Date and boundary validation", "",
        markdown_table(["Date field", "UTC dtype", "Invalid non-missing dates", "Earliest UTC", "Latest UTC"],
                       [(name, str(cfpb[name].dtype), int(cfpb[name + "_is_invalid"].sum()), str(cfpb[name].min()), str(cfpb[name].max())) for name in CFPB_DATES]), "",
        markdown_table(["Potentially incomplete boundary month", "Rows flagged"], boundary.items()), "",
        "### Standardized response counts", "",
        markdown_table(["Timely-response code", "Rows"], cfpb["timely_response_standardized"].value_counts().items()), "",
        markdown_table(["Complaint status", "Rows"], cfpb["complaint_status"].value_counts().items()), "",
        f"Unrecognized timely-response values flagged: {int(cfpb['timely_response_needs_review'].sum())}. "
        f"Unrecognized company statuses flagged: {int(cfpb['complaint_status_needs_review'].sum())}.", "",
        "## BANKING77 decisions", "",
        "1. **Original evidence:** `text` and `category` are untouched. `source_row_number` is the 1-based "
        "record position excluding the header, not a physical line number (some queries contain line breaks).",
        "2. **Stable IDs:** `query_id` is b77_ + SHA-256 of a JSON pair containing exact original text and "
        "label + an occurrence suffix. It is deterministic on reruns and stays with a unique content/label pair "
        "when rows are reordered. Exact duplicate records get suffixes 1, 2, etc., so IDs remain unique. "
        "Indistinguishable duplicates cannot have individually stable physical identities after reordering; "
        "their ID set stays the same. Editing text or its label intentionally creates a new ID. Hashes are "
        "identifiers, not anonymization or customer IDs.",
        "3. **Cleaned text:** `text_cleaned` only trims/collapses whitespace. It retains punctuation, case, "
        "apostrophes, negation, spelling, currency symbols, and other Unicode characters. No stopwords are "
        "removed and no spelling or labels are corrected. Empty queries get null cleaned text plus a missing flag.",
        "4. **Display and counts:** `intent_display` replaces underscores with spaces and uses readable "
        "capitalization (ATM/PIN remain uppercase). `original_character_count` uses original text; "
        "`character_count` uses cleaned text. `word_count` counts Unicode letter/number tokens, preserving "
        "internal apostrophes and splitting hyphens. These are word counts, not model tokens; punctuation "
        "is still present in the text fields.",
        "5. **Conservative duplicates:** `text_normalized` uses Unicode NFKC, case folding, and collapsed "
        "whitespace, preserving punctuation and negations. `normalized_group_id` hashes this key without the "
        "label, `normalized_duplicate_count` includes all group members, and `is_normalized_duplicate` "
        "flags every member, not just the later row. Missing/empty queries do not group together.",
        "6. **Label review:** `is_normalized_label_conflict` flags conservative groups containing multiple "
        "non-missing original labels. A separate `text_review_normalized` token key discards punctuation "
        "for additional review only; its `review_group_id`, `review_duplicate_count`, and `is_review_duplicate` "
        "identify candidates. `is_potential_label_conflict` includes conflicting token groups and conservative "
        "conflicts. This review key must not replace the cleaned or original text for modeling; punctuation "
        "can be meaningful. No conflicting labels are automatically fixed and no duplicates are removed.",
        "7. **Proposed business categories:** the original 77 labels remain in `category`. "
        "`business_category` comes from a separate versioned [mapping document](banking77_intent_mapping.md) "
        "and `services/intent_mapping.py`. Unknown future labels are Unmapped / review with a review flag. "
        "`business_category_mapping_version` records the mapping version. EDA now imports the same mapping, "
        "so there is one editable source of truth. These groups are proposals, not original annotations.", "",
        "### Duplicate and conflict outcomes", "",
        markdown_table(["Check", "Groups", "Rows flagged"], [
            ("Conservative normalized duplicates", duplicates, int(banking["is_normalized_duplicate"].sum())),
            ("Conservative normalized label conflicts", banking.loc[banking["is_normalized_label_conflict"], "normalized_group_id"].nunique(), int(banking["is_normalized_label_conflict"].sum())),
            ("Punctuation-insensitive review duplicates", review_duplicates, int(banking["is_review_duplicate"].sum())),
            ("Potential label conflicts for review", potential, int(banking["is_potential_label_conflict"].sum())),
        ]), "",
        "The EDA's pending_top_up versus top_up_reverted punctuation variant remains a review candidate. "
        "Instruction-like text highlighted in EDA is also retained; whitespace cleaning does not certify "
        "semantic quality, label correctness, or policy accuracy. Duplicate groups should stay together "
        "when making future evaluation splits to reduce leakage.", "",
        "### Text lengths and cleaning impact", "",
        markdown_table(["Measure", "Original text", "Cleaned text"], [
            ("Mean character count", f"{banking['original_character_count'].mean():.2f}", f"{banking['character_count'].mean():.2f}"),
            ("Minimum character count", banking["original_character_count"].min(), banking["character_count"].min()),
            ("Maximum character count", banking["original_character_count"].max(), banking["character_count"].max()),
            ("Queries with whitespace changes", "Not applicable", int((banking["text"] != banking["text_cleaned"]).fillna(False).sum())),
        ]), "",
        f"Missing source queries: {int(banking['text_is_missing'].sum())}; missing original labels: "
        f"{int(banking['category_is_missing'].sum())}; unmapped labels/rows needing review: "
        f"{int(banking['business_category_needs_review'].sum())}. No training frequency is interpreted as market demand.", "",
        "## Validation and source integrity", "",
        *["- PASS: " + check for check in checks], "",
        markdown_table(["Raw source", "SHA-256 before and after (identical)"],
                       [(path.name, hashes[path.resolve()]) for path in (cfpb_source, banking_source)]), "",
        "Both processed CSVs were saved to temporary files, loaded again with explicit schemas, and compared "
        "against their in-memory results before publication. Query IDs were recomputed on a "
        "second preprocessing pass and matched. File fingerprints confirm raw contents are unchanged.", "",
        "### Git exclusion", "",
        markdown_table(["Processed file", "Ignored by Git", "Already tracked in Git"],
                       [(Path(path).name, value["ignored"], value["tracked"]) for path, value in git_status.items()]), "",
        "The existing .gitignore already excludes data/**, including processed CSVs; it was left unchanged. "
        "Both files must be ignored and absent from Git's index. Documentation and Python code remain eligible "
        "for version control. The data report contains aggregate statistics, not customer records.", "",
        "## Using the pipeline and processed data", "", "```sh", "uv run python -m services.preprocessing", "",
        "uv run python -m unittest discover -s tests -v", "```", "",
        "The default run enforces the supplied-file baselines: 21,694 CFPB rows, 10,003 BANKING77 rows, and "
        "77 intents. For a deliberately different future export, use the expected-row/intent CLI options "
        "shown by `--help`; a mismatch fails before publishing output instead of silently losing data.", "",
        "CSV cannot retain Pandas dtypes. Use these schema-aware loaders instead of an unconfigured read_csv "
        "that could turn identifiers into numbers or literal BANKING77 words into nulls:", "", "```python",
        "from services.preprocessing import load_cfpb_cleaned, load_banking77_cleaned", "",
        "cfpb = load_cfpb_cleaned()", "banking77 = load_banking77_cleaned()", "```", "",
        "The loaders restore UTC dates, nullable integers, nullable booleans, and string identifiers. "
        "Derived nulls serialize as empty CSV cells; original BANKING77 text and labels retain their literal "
        "values, including empty strings or the word None if present. This pipeline loads both sources "
        "separately into memory; larger future files may need chunking.", "",
        "Outputs:", "",
        f"- `{cfpb_output.relative_to(ROOT) if cfpb_output.is_relative_to(ROOT) else cfpb_output}`",
        f"- `{banking_output.relative_to(ROOT) if banking_output.is_relative_to(ROOT) else banking_output}`", "",
    ]
    return "\n".join(lines)


def run_pipeline(cfpb_source=CFPB_SOURCE, banking_source=BANKING_SOURCE, cfpb_output=CFPB_OUTPUT,
                 banking_output=BANKING_OUTPUT, report_output=REPORT_OUTPUT, mapping_output=MAPPING_DOC,
                 expected_cfpb=21694, expected_banking=10003, expected_intents=77, verify_git=True):
    inputs = tuple(Path(path) for path in (cfpb_source, banking_source))
    outputs = tuple(Path(path) for path in (cfpb_output, banking_output, report_output, mapping_output))
    require(inputs[0].resolve() != inputs[1].resolve(), "Datasets must have separate input paths.")
    ensure_safe_paths(inputs, outputs)
    hashes = {path.resolve(): fingerprint(path) for path in inputs}
    cfpb_raw, banking_raw = (read_source(path) for path in inputs)
    cfpb, banking = clean_cfpb(cfpb_raw), clean_banking77(banking_raw)
    checks = validate_outputs(cfpb_raw, cfpb, banking_raw, banking, expected_cfpb, expected_banking, expected_intents)
    pd.testing.assert_series_equal(banking["query_id"], clean_banking77(banking_raw)["query_id"])
    checks.append("BANKING77 query IDs match across repeated preprocessing runs.")
    git_status = git_exclusion(outputs[:2]) if verify_git else {}
    if verify_git:
        require(all(value["ignored"] and not value["tracked"] for value in git_status.values()), "Processed outputs must be ignored and untracked in Git.")
        checks.append("Both processed CSVs are Git-ignored and untracked.")
    # Stage data first. Existing good outputs survive validation failures.
    staged = []
    try:
        for frame, destination, loader in ((cfpb, outputs[0], load_cfpb_cleaned), (banking, outputs[1], load_banking77_cleaned)):
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix=".preprocessing-", suffix=".csv", dir=destination.parent, delete=False) as temporary:
                stage = Path(temporary.name)
            staged.append((stage, destination))
            frame.to_csv(stage, index=False, encoding="utf-8", lineterminator="\n")
            pd.testing.assert_frame_equal(frame, loader(stage), check_dtype=False)
        checks.append("Processed CSV round trips preserve values, UTC dates, identifiers, and review flags.")
        for path in inputs:
            require(fingerprint(path) == hashes[path.resolve()], f"Raw source changed during processing: {path}.")
        checks.append("Raw source fingerprints match before and after preprocessing.")
        report = cleaning_report(cfpb_raw, cfpb, banking_raw, banking, hashes, (*inputs, *outputs[:2]), checks, git_status)
        for content, destination in ((report, outputs[2]), (mapping_document(), outputs[3])):
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix=".preprocessing-", suffix=".md", dir=destination.parent, delete=False) as temporary:
                temporary.write(content)
                staged.append((Path(temporary.name), destination))
        for stage, destination in staged:
            stage.replace(destination)
    finally:
        for stage, _ in staged:
            stage.unlink(missing_ok=True)
    return {"cfpb": cfpb, "banking77": banking, "checks": checks, "hashes": hashes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cfpb-input", type=Path, default=CFPB_SOURCE)
    parser.add_argument("--banking-input", type=Path, default=BANKING_SOURCE)
    parser.add_argument("--cfpb-output", type=Path, default=CFPB_OUTPUT)
    parser.add_argument("--banking-output", type=Path, default=BANKING_OUTPUT)
    parser.add_argument("--report", type=Path, default=REPORT_OUTPUT)
    parser.add_argument("--mapping-doc", type=Path, default=MAPPING_DOC)
    parser.add_argument("--expected-cfpb-rows", type=int, default=21694)
    parser.add_argument("--expected-banking-rows", type=int, default=10003)
    parser.add_argument("--expected-intents", type=int, default=77)
    args = parser.parse_args()
    result = run_pipeline(args.cfpb_input, args.banking_input, args.cfpb_output, args.banking_output,
                          args.report, args.mapping_doc, args.expected_cfpb_rows, args.expected_banking_rows,
                          args.expected_intents)
    for check in result["checks"]:
        print("PASS:", check)
    print(f"Saved {args.cfpb_output} and {args.banking_output}")
    print(f"Report: {args.report}")
    print(f"Mapping: {args.mapping_doc}")


if __name__ == "__main__":
    main()
