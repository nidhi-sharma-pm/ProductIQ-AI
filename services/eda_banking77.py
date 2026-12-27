"""Local BANKING77 EDA and separate CFPB comparison; no network or AI calls.

Run: uv run python -m services.eda_banking77
Only the Markdown report is written. Both source CSVs remain untouched.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
from html import escape
import math
from pathlib import Path
import re
import unicodedata

import pandas as pd

from services.eda import ROOT, fingerprint, fmt_pct, load_data, markdown_table, percent
from services.intent_mapping import PROPOSED_GROUPS, intent_mapping


# A small, explicit stopword list avoids a new dependency or downloaded corpus.
# Keep domain words 'top' and 'up' so the banking phrase 'top up' survives.
STOPWORDS = set("""a an the i me my mine we us our ours you your yours he she it its they them their
    this that these those am is are was were be been being have has had having do does did doing
    can could would should will shall may might must to of for from in on at by with about into
    as and or but if then than so because while when where what which who why how not no yes
    please want need like just get got getting make made know tell help trying try there here
    any some all much many more also still really now im i'm i've i'd i'll it's don't doesn't
    didn't can't cannot won't isn't aren't wasn't weren't hasn't haven't wouldn't shouldn't
    couldn't that's there's whats what's wheres where's hows how's thanks thank hello hi""".split())
TOKEN_PATTERN = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
DATASET_SOURCE = "https://github.com/PolyAI-LDN/task-specific-datasets"
PAPER_SOURCE = "https://aclanthology.org/2020.nlp4convai-1.5/"
CFPB_SOURCE = "https://www.consumerfinance.gov/data-research/consumer-complaints/"


def normalized_query(text):
    """Conservative duplicate key: Unicode, case, and whitespace only."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def tokens(text):
    """Unicode letter/number tokens; keep internal apostrophes, split hyphens."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    return TOKEN_PATTERN.findall(text)


def token_key(text):
    """More aggressive review key; punctuation differences are discarded."""
    return " ".join(tokens(text))


def taxonomy():
    """Backward-compatible access to the shared, proposed business mapping."""
    return intent_mapping()


def ranked_counts(series):
    """Stable ordering: largest count first, then original label alphabetically."""
    result = series.value_counts().rename_axis("Intent").reset_index(name="Count")
    return result.sort_values(["Count", "Intent"], ascending=[False, True]).reset_index(drop=True)


def duplicate_stats(keys, labels):
    valid = keys.notna() & keys.ne("").fillna(False)
    subset = pd.DataFrame({"key": keys[valid], "label": labels[valid]})
    counts = subset["key"].value_counts()
    repeated = counts[counts > 1]
    conflicts = subset.groupby("key")["label"].nunique(dropna=True)
    conflict_keys = conflicts[conflicts > 1].index.tolist()
    return {
        "extra_rows": int(subset["key"].duplicated().sum()),
        "groups": len(repeated), "participating_rows": int(repeated.sum()),
        "conflicts": len(conflict_keys), "conflict_keys": conflict_keys,
    }


def term_frequencies(token_lists, size=1, filtered=True):
    occurrences, documents = Counter(), Counter()
    for words in token_lists:
        terms = []
        for start in range(len(words) - size + 1):
            window = words[start:start + size]
            if filtered and any(word in STOPWORDS or word.isdigit() or len(word) < 2 for word in window):
                continue
            terms.append(" ".join(window))
        occurrences.update(terms)
        documents.update(set(terms))
    return occurrences, documents


def analyze_banking(raw, frame, inferred_types):
    if not {"text", "category"}.issubset(frame.columns):
        raise ValueError("BANKING77 CSV must contain text and category columns.")
    if frame.empty:
        raise ValueError("BANKING77 CSV contains no rows.")
    queries, labels = frame["text"], frame["category"]
    valid = queries.notna()
    if not valid.any() or not labels.notna().any():
        raise ValueError("At least one non-empty query and one intent label are required.")
    normalized = queries.map(lambda value: normalized_query(value) if pd.notna(value) else pd.NA).astype("string")
    lexical = queries.map(lambda value: token_key(value) if pd.notna(value) else pd.NA).astype("string")
    query_tokens = queries[valid].map(tokens)
    lengths = pd.DataFrame({
        "Characters": raw.loc[valid, "text"].str.len().astype(int),
        "Words": query_tokens.map(len).astype(int),
    })
    q1, q3 = lengths["Words"].quantile([0.25, 0.75])
    iqr = float(q3 - q1)
    long_cutoff = float(q3 + 1.5 * iqr)
    short = lengths["Words"].le(3)
    long = lengths["Words"].gt(long_cutoff)
    counts = ranked_counts(labels.dropna())
    count_values = counts["Count"]
    k, labeled_n = len(counts), int(count_values.sum())
    probabilities = count_values / labeled_n
    entropy = -float((probabilities * probabilities.map(math.log2)).sum())
    mapping = taxonomy()
    proposed = labels.map(mapping).fillna("Unmapped / review")
    group_counts = proposed.value_counts()
    group_sizes = pd.DataFrame({"intent": labels, "group": proposed}).dropna().groupby("group")["intent"].nunique()

    quality = {
        "Leading/trailing whitespace": int(raw.loc[valid, "text"].ne(raw.loc[valid, "text"].str.strip()).sum()),
        "Repeated spaces": int(raw.loc[valid, "text"].str.contains(r" {2,}").sum()),
        "Embedded line breaks": int(raw.loc[valid, "text"].str.contains(r"[\r\n]").sum()),
        "Tabs": int(raw.loc[valid, "text"].str.contains("\t").sum()),
        "Non-ASCII characters": int(raw.loc[valid, "text"].str.contains(r"[^\x00-\x7f]").sum()),
        "Unicode replacement character (possible decoding damage)": int(raw.loc[valid, "text"].str.contains("\ufffd").sum()),
        "Queries containing digits": int(raw.loc[valid, "text"].str.contains(r"\d").sum()),
        "Non-empty queries with no word tokens": int(lengths["Words"].eq(0).sum()),
        "HTML-like markup (review, not proof of HTML)": int(raw.loc[valid, "text"].str.contains(r"<[^>]+>").sum()),
        "URLs or email-like strings (review only)": int(raw.loc[valid, "text"].str.contains(r"https?://|www\.|[\w.+-]+@[\w.-]+", case=False).sum()),
        "Verification instructions addressed to 'you' (review heuristic)": int((
            raw.loc[valid, "text"].str.contains("verification results", case=False)
            & raw.loc[valid, "text"].str.contains(r"\byou\b", case=False)
            & raw.loc[valid, "text"].str.contains(r"\b(?:photos|images)\b", case=False)
        ).sum()),
    }
    label_variants = sorted(label for label in labels.dropna().unique() if not re.fullmatch(r"[a-z]+(?:_[a-z]+)*", label))
    label_normalized = labels.dropna().map(lambda value: re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_"))
    return {
        "raw": raw, "frame": frame, "types": inferred_types, "rows": len(frame), "columns": len(frame.columns),
        "missing": frame.isna().sum(), "valid_queries": int(valid.sum()), "counts": counts,
        "labeled_rows": labeled_n, "intent_count": k, "normalized": normalized, "lexical": lexical,
        "duplicate_records": int(raw.duplicated().sum()),
        "normalized_duplicate_records": int(pd.DataFrame({"query": normalized, "label": labels}).duplicated().sum()),
        "exact_duplicates": duplicate_stats(raw["text"].where(valid), labels),
        "normalized_duplicates": duplicate_stats(normalized, labels),
        "lexical_duplicates": duplicate_stats(lexical, labels),
        "lengths": lengths, "short": short, "long": long, "q1": float(q1), "q3": float(q3), "iqr": iqr,
        "long_cutoff": long_cutoff, "tokens": query_tokens.tolist(), "quality": quality,
        "count_mean": float(count_values.mean()), "count_std": float(count_values.std(ddof=0)),
        "count_cv": float(count_values.std(ddof=0) / count_values.mean()),
        "max_min_ratio": float(count_values.max() / count_values.min()),
        "normalized_entropy": entropy / math.log2(k) if k > 1 else 1.0,
        "groups": group_counts, "group_sizes": group_sizes, "mapping": mapping,
        "unmapped": sorted(set(labels.dropna()) - set(mapping)),
        "label_variants": label_variants,
        "label_collisions": int(labels.nunique() - label_normalized.nunique()),
    }


def summarize_cfpb(frame):
    """Describe CFPB independently; never concatenate it with BANKING77."""
    def column(name):
        return frame[name] if name in frame else pd.Series(pd.NA, index=frame.index, dtype="string")

    dates = pd.to_datetime(column("Date received"), format="mixed", errors="coerce", utc=True)
    return {
        "rows": len(frame), "columns": len(frame.columns),
        "companies": int(column("Company").nunique()), "products": int(column("Product").nunique()),
        "issues": int(column("Issue").nunique()), "start": dates.min(), "end": dates.max(),
        "narrative_column": "Consumer complaint narrative" in frame,
        "narratives": int(column("Consumer complaint narrative").notna().sum()),
        "company_names": column("Company").dropna().value_counts().to_dict(),
        "product_names": column("Product").dropna().value_counts().to_dict(),
    }


def safe_text(value):
    """Show source queries as inert Markdown table text, never executable HTML."""
    return escape(str(value), quote=False).replace("\\", "\\\\").replace("`", "\\`").replace("*", "\\*").replace("_", "\\_").replace("[", "\\[").replace("]", "\\]")


def intent_table(rows, labeled_n, all_n, mapping):
    return markdown_table(
        ["Original intent label", "Queries", "% of labeled rows", "% of all rows", "Proposed ProductIQ category"],
        [(row["Intent"], f"{row['Count']:,}", fmt_pct(percent(row["Count"], labeled_n)),
          fmt_pct(percent(row["Count"], all_n)), mapping.get(row["Intent"], "Unmapped / review"))
         for _, row in rows.iterrows()],
    )


def frequency_table(token_lists, size=1, filtered=True, limit=20):
    occurrences, documents = term_frequencies(token_lists, size, filtered)
    ordered = sorted(occurrences, key=lambda term: (-occurrences[term], term))[:limit]
    return markdown_table(
        ["Word / phrase", "Occurrences", "Queries containing it", "% of non-empty queries"],
        [(safe_text(term), f"{occurrences[term]:,}", f"{documents[term]:,}", fmt_pct(percent(documents[term], len(token_lists))))
         for term in ordered],
    )


def example_table(stats, indices):
    frame, raw, lengths = stats["frame"], stats["raw"], stats["lengths"]
    return markdown_table(
        ["Original intent", "Characters", "Word tokens", "Source query"],
        [(frame.loc[ix, "category"], lengths.loc[ix, "Characters"], lengths.loc[ix, "Words"], safe_text(raw.loc[ix, "text"]))
         for ix in indices],
    )


def render_report(stats, cfpb, banking_path, cfpb_path, hashes, as_of):
    s, n, counts = stats, stats["rows"], stats["counts"]
    frame, raw = s["frame"], s["raw"]
    top = counts.head(10)
    bottom = counts.sort_values(["Count", "Intent"], ascending=[True, True]).head(10)
    max_count, min_count = int(counts["Count"].max()), int(counts["Count"].min())
    ratio = s["max_min_ratio"]
    # Explicit heuristic, not a universal statistical definition of balance.
    balance = "roughly balanced by this report's heuristic" if ratio <= 1.5 else (
        "moderately imbalanced by this report's heuristic" if ratio <= 10 else "strongly imbalanced by this report's heuristic"
    )
    uniformity = "Counts are exactly uniform." if min_count == max_count else "Counts are not exactly uniform."
    definitions = {
        "text": "Banking text labeled by intent, generally a customer's question or request. Some entries need review for support-like wording.",
        "category": "The original intent label: the type of help the query is asking for. It is not a sentiment or severity label.",
    }
    lines = [
        "# ProductIQ AI — BANKING77 Exploratory Data Analysis", "",
        f"Generated (UTC): {as_of}", "",
        "This analysis uses local CSV files only. No data was sent to an external API. Neither source file was "
        "modified, and their SHA-256 fingerprints were checked before and after analysis. No dashboard or model was built.", "",
        markdown_table(["Input", "Bytes", "SHA-256 (unchanged)"],
                       [(path.name, f"{path.stat().st_size:,}", hashes[path.resolve()]) for path in (banking_path, cfpb_path)]), "",
        f"Pandas version: {pd.__version__}. All counts are computed from these files, not copied from published dataset statistics.", "",
        "## 1. Dataset overview", "",
        f"**{n:,} rows, {s['columns']} columns, and {s['intent_count']} distinct non-missing original intent labels.** "
        "A row is one labeled query; it does not identify a unique person, customer account, company, or event date.", "",
        f"[PolyAI describes BANKING77]({DATASET_SOURCE}) as a banking intent dataset with 10,003 training examples, "
        "3,080 test examples, and 77 intents. The supplied file matches the published training dimensions, "
        "but matching dimensions alone do not authenticate its contents. Only the supplied train.csv is analyzed; "
        "no test set was downloaded or evaluated. See also the [dataset paper]"
        f"({PAPER_SOURCE}).", "",
        markdown_table(["Column", "Simple English", "Inferred Pandas dtype", "Missing", "Missing %"],
                       [(name, definitions.get(name, "Additional field; confirm meaning with the source provider."),
                         s["types"][name], f"{s['missing'][name]:,}", fmt_pct(percent(s["missing"][name], n))) for name in frame]), "",
        "Text and labels are retained as strings. Blank/whitespace-only values and Pandas' default NA tokens are "
        "counted as missing. Whitespace trimming is in memory only; source text remains available for examples "
        "and exact-duplicate checks. No records are removed. Percentages distinguish all rows from non-missing-label rows.", "",
        "### Duplicate and conflicting-label checks", "",
        f"Exact duplicate full records: **{s['duplicate_records']:,}**. "
        f"Duplicate query/label pairs after conservative normalization: **{s['normalized_duplicate_records']:,}**.", "",
        markdown_table(["Query comparison", "Repeated query groups", "Participating rows", "Extra rows beyond first", "Groups with conflicting labels"],
                       [(name, item["groups"], item["participating_rows"], item["extra_rows"], item["conflicts"])
                        for name, item in [("Exact source text", s["exact_duplicates"]),
                                           ("Unicode + case + whitespace", s["normalized_duplicates"]),
                                           ("Word tokens; punctuation discarded (review only)", s["lexical_duplicates"])]]), "",
        "A conflicting group has more than one distinct non-missing original intent label. Conservative normalization "
        "uses Unicode NFKC, case folding, and collapsed whitespace. The token-based check additionally removes punctuation "
        "and splits hyphens; it flags possible semantic duplicates, not proof that every punctuation difference is meaningless.", "",
    ]
    for key_name, column_name in [("normalized_duplicates", "normalized"), ("lexical_duplicates", "lexical")]:
        conflicts = s[key_name]["conflict_keys"]
        if conflicts:
            lines += [f"Conflicting-label candidates — {key_name.replace('_', ' ')}:", ""]
            indices = frame.index[s[column_name].isin(conflicts)]
            lines += [example_table(s, indices), "",
                      "Review these examples before creating a clean training/evaluation split. Keep original labels "
                      "and record any adjudicated changes separately; this script does not relabel them.", ""]
    lines += ["## 2. Customer intent coverage", "",
              "These frequencies describe **training-set representation, not actual market demand, complaint "
              "prevalence, customer incidence, or product importance**. Intent means the purpose of a query; "
              "many queries request information rather than report a problem.", "",
              "### All original intents, counts, percentages, and proposed group mapping", "",
              intent_table(counts, s["labeled_rows"], n, s["mapping"]), "",
              "The table preserves every original label, including capitalization and punctuation. Proposed categories "
              "are ProductIQ design suggestions and are not BANKING77 ground truth.", "",
              "### Top 10 intents by training examples", "",
              intent_table(top, s["labeled_rows"], n, s["mapping"]), "",
              "### Bottom 10 intents by training examples", "",
              intent_table(bottom, s["labeled_rows"], n, s["mapping"]), "",
              "Ties are ordered alphabetically by original label. Top and bottom mean example count, not customer priority.", "",
              "### Three source queries for each top-10 intent", "",
              "Examples are the first three distinct, non-empty source queries in CSV order for each selected intent; "
              "they are not generated or cherry-picked by severity. Fewer are shown if fewer than three are available. "
              "Line breaks are flattened for display; Markdown/HTML formatting is escaped.", ""]
    for label in top["Intent"]:
        indices = frame.index[frame["category"].eq(label).fillna(False) & frame["text"].notna()]
        distinct = raw.loc[indices, "text"].drop_duplicates().head(3).index
        lines += [f"#### `{label}`", "", example_table(s, distinct), ""]
    lines += ["### Class balance", "",
              markdown_table(["Measure", "Value"], [
                  ("Intent count", s["intent_count"]), ("Fewest examples in an intent", min_count),
                  ("Most examples in an intent", max_count), ("Mean per intent", f"{s['count_mean']:.2f}"),
                  ("Population standard deviation", f"{s['count_std']:.2f}"),
                  ("Coefficient of variation (standard deviation / mean)", f"{s['count_cv']:.3f}"),
                  ("Largest / smallest intent", f"{ratio:.2f}x"),
                  ("Largest intent share of labeled examples", fmt_pct(percent(max_count, s["labeled_rows"]))),
                  ("Equal-share reference (100 / number of intents)", fmt_pct(100 / s["intent_count"])),
                  ("Normalized class entropy (1 means uniform)", f"{s['normalized_entropy']:.4f}"),
              ]), "",
              f"The dataset is **{balance}**. {uniformity} For a transparent descriptive rule, "
              "this report calls a largest/smallest ratio up to 1.5 roughly balanced, above 1.5 through 10 "
              "moderately imbalanced, and above 10 strongly imbalanced. These are analyst conventions, not statistical tests. "
              "Entropy summarizes the whole distribution and can remain high even when a few labels are underrepresented. "
              "Report per-intent performance and macro-F1 later so a high overall score cannot hide weak small classes.", "",
              "## 3. Query text analysis", "",
              "Character lengths count Unicode characters in the original non-empty text, including punctuation and "
              "spaces. Word lengths count Unicode letter/number tokens after case folding; internal apostrophes are "
              "retained and hyphens split words. These are word tokens, not model/API tokens. "
              f"Denominator: {s['valid_queries']:,} non-empty queries.", "",
              markdown_table(["Length unit", "Mean", "Minimum", "Median", "95th percentile", "Maximum"],
                             [(name, f"{series.mean():.2f}", int(series.min()), f"{series.median():.2f}",
                               f"{series.quantile(.95):.2f}", int(series.max())) for name, series in s["lengths"].items()]), "",
              "### Frequently occurring words and phrases", "",
              "All counts below are corpus coverage, not sentiment, severity, unique customers, or demand. "
              "Occurrences count repetitions; query coverage counts a term once per query. Matching is case-insensitive. "
              "No stemming, spelling correction, or language model is used.", "",
              "Unfiltered top 15 word tokens (shows common grammatical words too):", "",
              frequency_table(s["tokens"], filtered=False, limit=15), "",
              "Top 20 content words:", "", frequency_table(s["tokens"]), "",
              "Top 20 two-word phrases:", "", frequency_table(s["tokens"], 2), "",
              "Top 20 three-word phrases:", "", frequency_table(s["tokens"], 3), "",
              "Filtering removes a small explicit English stopword list, single-character tokens, and number-only "
              "tokens. The exact list is STOPWORDS in the script; it is a heuristic. 'top' and 'up' are retained as "
              "banking terms. Phrases must be contiguous in the original token sequence with every word passing "
              "the filter; removing stopwords does not join distant words into artificial phrases. Tokenization can "
              "bridge punctuation and line breaks, so these counts are lexical signals rather than linguistic parsing.", "",
              "### Unusually short or long queries", "",
              f"- Short-query review rule: **3 or fewer word tokens** → **{int(s['short'].sum()):,} queries "
              f"({fmt_pct(percent(s['short'].sum(), s['valid_queries']))})**.",
              f"- Long-query rule: more than Q3 + 1.5 × IQR word tokens. Q1 = {s['q1']:g}, Q3 = {s['q3']:g}, "
              f"IQR = {s['iqr']:g}, cutoff = **{s['long_cutoff']:g}** → **{int(s['long'].sum()):,} queries "
              f"({fmt_pct(percent(s['long'].sum(), s['valid_queries']))})**.",
              "- IQR is the middle-half spread. These rules identify examples to inspect, not rows to delete. "
              "Short queries can be valid; long queries can carry useful context.", "",
              "Three shortest queries (word count, then character count, then source order):", "",
              example_table(s, s["lengths"].sort_values(["Words", "Characters"], kind="stable").head(3).index), "",
              "Three longest queries (word count, then character count, then source order):", "",
              example_table(s, s["lengths"].sort_values(["Words", "Characters"], ascending=False, kind="stable").head(3).index), "",
              "### Text quality and inconsistencies", "",
              markdown_table(["Check", "Queries", "% of non-empty queries"],
                             [(name, f"{count:,}", fmt_pct(percent(count, s["valid_queries"]))) for name, count in s["quality"].items()]), "",
              f"Original labels outside consistent lowercase_snake_case: **{', '.join(s['label_variants']) or 'None'}**. "
              f"Extra labels collapsing under case/punctuation normalization: **{s['label_collisions']}**.", "",
              "Non-ASCII characters are not automatically errors; they can be currency symbols or legitimate spelling. "
              "Digits are not automatically personal information. These checks are not a full privacy scan, spellchecker, "
              "or semantic label audit. Informal phrasing, contractions, punctuation variants, and line breaks should be "
              "handled consistently in future preprocessing while preserving source text. No spelling fixes are applied.", "",
              ]
    instruction_count = s["quality"]["Verification instructions addressed to 'you' (review heuristic)"]
    if instruction_count:
        lines += [f"**Content-role review:** {instruction_count:,} entries mention verification results, address 'you', "
                  "and mention photos/images. The longest examples above illustrate instruction-style wording, "
                  "rather than a straightforward customer question. Review them for role/template contamination "
                  "before treating every row as natural customer language. This heuristic does not establish their "
                  "origin or prove a wrong intent label. Any ages, locations, or timing claims in those excerpts "
                  "are dataset text, not validated current banking policy and must not be served as authoritative advice.", ""]
    lines += ["## 4. Proposed business categories and product analysis", "",
              "### Proposed ProductIQ grouping (not original labels)", "",
              "The exact mapping of every observed original label is in the all-intents table above and PROPOSED_GROUPS "
              "in the script. Each label gets one primary group, so totals do not double-count. Groups can differ by "
              "product team: for example, lost cards could belong to Cards or Security; this proposal uses Security. "
              "Reverted card payments are grouped with Refunds and reversals; supported cards/currencies with funding. "
              "Validate these choices with stakeholders before using them as official reporting categories.", "",
              markdown_table(["Proposed category", "Original intents represented", "Training queries", "% of all rows"],
                             [(name, int(s["group_sizes"].get(name, 0)), f"{count:,}", fmt_pct(percent(count, n)))
                              for name, count in s["groups"].items()]), "",
              f"Observed labels without a proposed mapping: **{', '.join(s['unmapped']) or 'None'}**. "
              "Unknown labels in future files are explicitly assigned Unmapped / review, never silently dropped.", "",
              "### Potential pain points and research opportunities", "",
              "The following are hypotheses suggested by label meanings and query wording, not verified causes, "
              "measured pain severity, or a market-priority ranking. Counts are training coverage only.", "",
              markdown_table(["Area to investigate", "Source intent examples", "Possible product opportunity", "Evidence to collect next"], [
                  ("Payment fees and unfamiliar charges", "card_payment_fee_charged; transaction_charged_twice; card_payment_not_recognised", "Clear fee explanations, transaction details, and dispute entry points", "Live ticket themes, transaction outcomes, customer interviews"),
                  ("Missing or pending money", "pending_transfer; transfer_not_received_by_recipient; pending_top_up", "Status timelines, realistic expectations, and traceable next steps", "Processing logs, actual delay distributions, support contacts"),
                  ("Refund uncertainty", "request_refund; Refund_not_showing_up; reverted_card_payment?", "Explain refund vs reversal and provide refund status", "Merchant/refund events and unresolved support cases"),
                  ("Card setup and reliability", "activate_my_card; card_arrival; contactless_not_working; virtual_card_not_working", "Guided activation, delivery tracking, and troubleshooting", "Activation funnels and failure telemetry"),
                  ("Cash withdrawal concerns", "wrong_amount_of_cash_received; cash_withdrawal_charge; card_swallowed", "ATM incident reporting and transparent fees", "ATM incident records and resolution outcomes"),
                  ("Identity and account access", "unable_to_verify_identity; passcode_forgotten; lost_or_stolen_phone", "Clear verification guidance and safe recovery journeys", "Verification drop-off and recovery success"),
              ]), "",
              "### Dashboard KPIs and visualizations to build later", "",
              markdown_table(["Scope", "KPI", "Suggested visualization"], [
                  ("BANKING77 dataset coverage", "Examples per original intent and proposed group, with shares", "Sorted horizontal bars; clearly label training examples"),
                  ("BANKING77 dataset quality", "Missing text/labels, duplicate queries, label-conflict candidates", "Quality scorecards and a review table"),
                  ("BANKING77 text coverage", "Character/word lengths, short/long review fractions", "Histogram and box plot by intent"),
                  ("BANKING77 lexical coverage", "Frequent words/phrases and query coverage", "Horizontal bars with counts and denominators"),
                  ("CFPB observed complaints", "Monthly complaints, issue shares, company response/timely flags", "Separate trend lines, issue bars, and response bars"),
                  ("Future held-out model evaluation", "Accuracy, macro-F1, balanced accuracy, per-intent recall/F1", "Scorecards and intent confusion heatmap, with split/sample sizes"),
                  ("Future retrieval evaluation", "Correct-intent retrieval recall@k; grounded-answer quality on separate answerable QA data", "Evaluation table and failure examples"),
              ]), "",
              "No model or retrieval scores are available yet. Do not invent them. BANKING77 has no dates, company "
              "identifiers, resolutions, satisfaction, cost, or response times, so it cannot supply those business KPIs. "
              "Dataset counts must be visibly separated from operational complaint counts.", "",
              "## 5. Comparison with the local CFPB dataset", "",
              "**These files were analyzed independently. They were not merged, joined, deduplicated across sources, "
              "or assumed to share customers or companies.** No category mapping between the datasets is asserted.", "",
              markdown_table(["Dimension", "BANKING77 train.csv", "Local CFPB customer_complaints.csv"], [
                  ("Size", f"{n:,} rows × {s['columns']} columns", f"{cfpb['rows']:,} rows × {cfpb['columns']} columns"),
                  ("Unit of observation", "Labeled banking query", "Reported complaint record"),
                  ("Primary labels", f"{s['intent_count']} original intents", f"{cfpb['issues']} issue categories; separate sub-issues"),
                  ("Text", f"{s['valid_queries']:,} non-empty queries", f"{cfpb['narratives']:,} narratives; narrative column {'present' if cfpb['narrative_column'] else 'absent'}"),
                  ("Time", "No timestamp column", f"Received: {cfpb['start']} through {cfpb['end']}"),
                  ("Company/product scope", "No company or customer identifiers", f"{cfpb['companies']} companies; {cfpb['products']} product categories"),
                  ("Response/outcome", "No answers or outcomes", "Response categories and timely flag, not satisfaction"),
                  ("Frequency interpretation", "Training coverage, not demand", "Complaint counts in this export, not population incidence"),
                  ("ProductIQ contribution", "Intent taxonomy, query language, classification examples", "Complaint themes, time trends, response patterns"),
              ]), "",
              "CFPB company scope: " + "; ".join(f"{name}: {count:,}" for name, count in cfpb["company_names"].items()) + ".", "",
              "CFPB product scope: " + "; ".join(f"{name}: {count:,}" for name, count in cfpb["product_names"].items()) + ".", "",
              "### How both can support ProductIQ", "",
              "- **Dashboard:** give BANKING77 an Intent & Training Coverage view and CFPB a Complaint Evidence view. "
              "Keep filters, totals, dates, and source labels separate. Do not add their rows into a shared customer total "
              "or compare their label percentages as equivalent measures.",
              "- **Classification:** BANKING77 provides supervised query-to-intent examples. Preserve the 77 original "
              "labels and evaluate the optional broader grouping separately. CFPB issue labels belong to a different "
              "taxonomy; using them for another classifier needs its own inputs and validation. The local CFPB file "
              "has no narratives for text-to-issue training.",
              "- **RAG:** BANKING77 can support retrieving similar labeled queries or few-shot intent examples. "
              "It does not contain verified banking answers, policies, or procedures. Product-knowledge RAG needs "
              "separately authorized documents with answers and source metadata. CFPB aggregates can be retrieved "
              "through a Pandas tool; absent narratives cannot be reconstructed.",
              "- **Agents:** a future routing agent can propose an intent and ask for clarification; a separate analyst "
              "agent can query CFPB aggregates and draft evidence-backed hypotheses. Neither dataset authorizes money "
              "movement or supplies the product-specific procedures needed to perform banking actions.",
              "- **Evaluation:** BANKING77 supports held-out intent prediction and same-intent retrieval tests. "
              "Use macro-F1 (giving each intent equal weight), balanced accuracy (average recall across intents), "
              "per-label recall, and confusion matrices. Measure out-of-scope rejection on additional suitable data; "
              "this closed 77-label set alone does not test unknown intents or answer correctness.",
              "- **Leakage prevention:** group conservative and reviewed semantic duplicates before splitting training "
              "and validation data. Keep the eventual test queries out of fine-tuning data, few-shot prompts, and "
              "retrieval indexes used to predict their labels. Retrieve training examples only. Review conflicts before "
              "splitting; otherwise near-identical wording can inflate evaluation scores.", "",
              "### Important limitations", "",
              f"BANKING77 is a curated, English banking-intent benchmark described in the [2020 paper]({PAPER_SOURCE}), "
              "not a current market survey or stream of observed demand. Coverage can differ from the app's users, "
              "products, terminology, and modern workflows. A single label per query does not measure multi-intent "
              "needs, sentiment, urgency, severity, actual financial loss, or business impact. Similar labels can be "
              "ambiguous; these checks cannot certify semantic correctness across all examples.", "",
              f"[CFPB cautions]({CFPB_SOURCE}) that complaint records are not representative of all customers' "
              "experiences and company volume needs size/market-share context. This local export has narrow "
              "company/product coverage, missing narratives, and incomplete boundary months. No common customer or "
              "company key connects the files. Any later cross-taxonomy mapping is a reviewed analytical proposal, "
              "not a factual linkage between people or incidents.", "",
              "## 6. Reproduce the analysis", "", "```sh", "uv run python -m services.eda_banking77", "```", "",
              "Optional paths:", "", "```sh",
              "uv run python -m services.eda_banking77 --input data/raw/train.csv --cfpb data/raw/customer_complaints.csv --output docs/eda_banking77_report.md",
              "```", "",
              "Uses Pandas and Python's standard library only; no new dependency is needed. Both files are loaded into "
              "memory, which is suitable for these inputs; much larger future files may need chunked analysis. "
              "The report includes source query excerpts as requested, so review its contents before sharing it outside the project.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/raw/train.csv")
    parser.add_argument("--cfpb", type=Path, default=ROOT / "data/raw/customer_complaints.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/eda_banking77_report.md")
    args = parser.parse_args()
    inputs = (args.input, args.cfpb)
    for path in inputs:
        if args.output.resolve() == path.resolve() or (args.output.exists() and args.output.samefile(path)):
            parser.error("Report output cannot overwrite either source dataset.")
    if args.input.resolve() == args.cfpb.resolve():
        parser.error("BANKING77 and CFPB must be separate input files.")
    hashes = {path.resolve(): fingerprint(path) for path in inputs}
    raw, frame, inferred_types = load_data(args.input)
    stats = analyze_banking(raw, frame, inferred_types)
    _, cfpb_frame, _ = load_data(args.cfpb)
    if not {"Company", "Issue", "Date received"}.issubset(cfpb_frame):
        raise ValueError("CFPB comparison requires Company, Issue, and Date received columns.")
    cfpb = summarize_cfpb(cfpb_frame)
    report = render_report(stats, cfpb, args.input, args.cfpb, hashes, datetime.now(timezone.utc).isoformat())
    for path in inputs:
        if fingerprint(path) != hashes[path.resolve()]:
            raise RuntimeError(f"Input changed during analysis: {path}; report not saved.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    print(f"BANKING77: {stats['rows']:,} rows, {stats['columns']} columns, {stats['intent_count']} intents.")
    print(f"Exact duplicate records: {stats['duplicate_records']}; conservative duplicate query groups: {stats['normalized_duplicates']['groups']}.")
    print(f"Conflicting groups: exact={stats['exact_duplicates']['conflicts']}, conservative={stats['normalized_duplicates']['conflicts']}, punctuation-insensitive={stats['lexical_duplicates']['conflicts']}.")
    print(f"Class count range: {stats['counts']['Count'].min()}–{stats['counts']['Count'].max()}; largest/smallest: {stats['max_min_ratio']:.2f}x.")
    print(f"Proposed taxonomy covers {stats['intent_count'] - len(stats['unmapped'])}/{stats['intent_count']} observed labels.")
    print(f"CFPB analyzed separately: {cfpb['rows']:,} rows; datasets not merged.")
    print("Both source SHA-256 fingerprints unchanged.")
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
