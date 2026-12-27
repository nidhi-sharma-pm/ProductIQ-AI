"""Literal BANKING77 research tools. Training coverage is never market demand."""
from collections import Counter
import math
import pandas as pd
import streamlit as st
from services.eda_banking77 import tokens, STOPWORDS

NEGATIONS = {"not", "no", "never", "cannot", "can't", "don't", "didn't", "doesn't", "isn't", "aren't", "won't", "wouldn't", "shouldn't", "couldn't", "hasn't", "haven't", "wasn't", "weren't"}
CONTENT_STOPWORDS = STOPWORDS - NEGATIONS
LENGTH_OPTIONS = ("All lengths", "Short (≤5 words)", "Medium (6–20 words)", "Long (>20 words)")


def available_intents(frame, categories=()):
    scoped = frame.loc[frame.business_category.isin(categories)] if categories else frame
    return sorted(scoped.category.dropna().unique(), key=lambda value: scoped.loc[scoped.category.eq(value), "intent_display"].iloc[0].casefold())


def filter_queries(frame, search="", categories=(), intents=(), length="All lengths"):
    mask = pd.Series(True, index=frame.index)
    query = search.strip()
    if query:
        mask &= (frame.text.astype("string").str.contains(query, case=False, regex=False, na=False)
                 | frame.intent_display.astype("string").str.contains(query, case=False, regex=False, na=False))
    if categories:
        mask &= frame.business_category.isin(categories)
    if intents:
        mask &= frame.category.isin(intents)
    if length == LENGTH_OPTIONS[1]:
        mask &= frame.word_count.le(5).fillna(False)
    elif length == LENGTH_OPTIONS[2]:
        mask &= frame.word_count.between(6, 20).fillna(False)
    elif length == LENGTH_OPTIONS[3]:
        mask &= frame.word_count.gt(20).fillna(False)
    elif length != LENGTH_OPTIONS[0]:
        raise ValueError("Unknown query length filter.")
    return frame.loc[mask].copy()


def paginate(frame, page=1, size=10, sort="Source order", descending=False):
    if size not in (10, 25, 50):
        raise ValueError("Page size must be 10, 25, or 50.")
    column = {"Source order": "source_row_number", "Intent": "intent_display", "Word count": "word_count", "Customer query": "text"}.get(sort)
    if column is None:
        raise ValueError("Unknown query sort order.")
    ordered = frame.sort_values([column, "query_id"], ascending=[not descending, True], kind="stable")
    pages = max(1, math.ceil(len(frame) / size))
    page = min(max(1, int(page)), pages)
    return ordered.iloc[(page - 1) * size:page * size].copy(), page, pages


def coverage_distribution(frame, column):
    counts = frame[column].fillna("Not recorded").value_counts().rename_axis(column).reset_index(name="examples")
    counts = counts.sort_values(["examples", column], ascending=[False, True]).reset_index(drop=True)
    counts["share"] = counts.examples / len(frame) * 100 if len(frame) else 0.0
    return counts


def compute_language_patterns(texts):
    """Count contiguous tokens; keep negations and never edit original queries."""
    words, phrases = Counter(), Counter()
    for text in texts:
        terms = tokens(str(text))
        informative = lambda value: len(value) > 1 and not value.isdigit() and value not in CONTENT_STOPWORDS
        words.update(value for value in terms if informative(value))
        phrases.update(" ".join(pair) for pair in zip(terms, terms[1:]) if all(informative(value) for value in pair))
    def table(counter):
        return pd.DataFrame(sorted(counter.items(), key=lambda item: (-item[1], item[0])), columns=["Term", "Occurrences"])
    return table(words), table(phrases)


@st.cache_data(show_spinner=False, max_entries=16)
def language_patterns(texts):
    """Cached sample-data analysis; uploads call the uncached function."""
    return compute_language_patterns(texts)


def diverse_examples(frame, limit=5):
    """Greedy lexical diversity, not a semantic model or representative survey."""
    if frame.empty:
        return frame.copy()
    unique = frame.sort_values("query_id").drop_duplicates("text_review_normalized").copy()
    word_sets = {index: set(tokens(row.text)) for index, row in unique.iterrows()}
    median = unique.word_count.median()
    first = (unique.word_count - median).abs().sort_values(kind="stable").index[0]
    selected = [first]
    remaining = set(unique.index) - {first}
    while remaining and len(selected) < limit:
        def score(index):
            distances = [1 - len(word_sets[index] & word_sets[other]) / max(1, len(word_sets[index] | word_sets[other])) for other in selected]
            return min(distances)
        best = sorted(remaining, key=lambda index: (-score(index), unique.loc[index, "query_id"]))[0]
        if score(best) < .12:
            break
        selected.append(best)
        remaining.remove(best)
    return unique.loc[selected].copy()


def intent_profile(frame, intent, examples=3):
    group = frame.loc[frame.category.eq(intent)]
    if group.empty:
        return None
    words, phrases = language_patterns(tuple(group.text.dropna()))
    return {"intent": intent, "label": group.intent_display.iloc[0], "category": group.business_category.iloc[0],
            "count": len(group), "share": 100 * len(group) / len(frame), "average_words": float(group.word_count.mean()),
            "phrases": phrases.head(5), "words": words.head(10), "examples": diverse_examples(group, examples)}


def research_questions(intent):
    label = (intent or "").casefold()
    if any(term in label for term in ("arrival", "delivery")):
        rule, questions = "delivery-related intent label", ["Are people looking for delivery tracking?", "Are delivery timelines unclear, and would proactive updates help?"]
    elif any(term in label for term in ("refund", "reverted")):
        rule, questions = "refund/reversal-related intent label", ["Do people need clearer refund or reversal status?", "What information would help distinguish a refund request from a missing refund?"]
    elif any(term in label for term in ("fee", "charge", "interest")):
        rule, questions = "fee/charge-related intent label", ["Are people asking for clearer explanations of charges?", "Would transaction details or fee previews address the uncertainty expressed here?"]
    elif any(term in label for term in ("transfer", "pending", "top_up")):
        rule, questions = "money-movement/status-related intent label", ["What status or next-step information do these requests seek?", "Would clearer processing expectations help, and how could we validate that?"]
    elif any(term in label for term in ("identity", "verify", "passcode", "lost")):
        rule, questions = "verification/access-related intent label", ["Which verification or account-access step needs explanation?", "What safe recovery guidance would a product-specific research study need to test?"]
    else:
        rule, questions = "general research fallback", ["What information or action are people requesting in these examples?", "Which product-specific evidence would distinguish the possible unmet needs?"]
    return rule, [*questions, "What additional customer research or product evidence would confirm or refute these hypotheses?"]


def selection_changes(selected, page_ids, edited_rows):
    """Resolve editor row positions to stable IDs before changing selection."""
    result = set(selected)
    for position, changes in edited_rows.items():
        index = int(position)
        if 0 <= index < len(page_ids) and "Select" in changes:
            if changes["Select"]:
                result.add(page_ids[index])
            else:
                result.discard(page_ids[index])
    return sorted(result)
