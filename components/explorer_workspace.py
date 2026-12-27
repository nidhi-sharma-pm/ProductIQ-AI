"""BANKING77 browsing, intent research, and session evidence presentation."""
from html import escape
import hashlib
import math
import pandas as pd
import streamlit as st

from services.runtime_config import source_labels
from components.ui import pill
from components.explorer_charts import examples_bar, pattern_bar
from services.customer_explorer import (
    available_intents, filter_queries, paginate, coverage_distribution, language_patterns,
    intent_profile, research_questions, selection_changes, LENGTH_OPTIONS,
)
from services.evidence import evidence_store, save_evidence, remove_evidence, update_note, clear_evidence, evidence_frame, evidence_csv

EXPLORER_TABS = ("Customer Explorer", "Intent Analysis", "Saved Evidence")
INFO = "BANKING77 contains labelled banking training examples, not unique customers, live complaint volumes, or actual market demand. Text is not verified banking policy. Business categories are ProductIQ's proposed grouping of the original intents."
CONFIG = {"displayModeBar": False, "responsive": True}


def switch_tab(name):
    st.session_state.ce_tab = name


def reset_page():
    st.session_state.ce_page = 1


def reset_explorer_filters():
    for key in ("ce_search", "ce_categories", "ce_intents", "ce_length"):
        st.session_state.pop(key, None)
    reset_page()


def clear_search():
    st.session_state.pop("ce_search", None)
    reset_page()


def search_filters(frame):
    search, clear = st.columns([7, 1], vertical_alignment="bottom")
    with search:
        query = st.text_input("Search customer queries", placeholder="Search customer queries, keywords or intents...", key="ce_search", on_change=reset_page,
                              help="Case-insensitive literal substrings in the original query or readable intent label. Punctuation is literal; this is not semantic search.", type="search")
    with clear:
        st.button("Clear search", on_click=clear_search, width="stretch", disabled=not query)
    with st.container(border=True, key="filters_ce"):
        category, intent, length, reset = st.columns([2.5, 3, 2, 1.3], vertical_alignment="bottom")
        with category:
            categories = st.multiselect("Business Category", sorted(frame.business_category.dropna().unique()), placeholder="All business categories", key="ce_categories", on_change=reset_page)
        labels = frame.drop_duplicates("category").set_index("category").intent_display.to_dict()
        choices = available_intents(frame, categories)
        if "ce_intents" in st.session_state:
            pruned = [value for value in st.session_state.ce_intents if value in choices]
            if pruned != st.session_state.ce_intents:
                st.session_state.ce_intents = pruned
        with intent:
            intents = st.multiselect("Customer Intent", choices, format_func=lambda value: labels.get(value, value), placeholder="All available intents", key="ce_intents", on_change=reset_page)
        with length:
            selected_length = st.selectbox("Query Length", LENGTH_OPTIONS, key="ce_length", on_change=reset_page)
        with reset:
            st.button("Reset Filters", on_click=reset_explorer_filters, icon=":material/restart_alt:", width="stretch")
    return filter_queries(frame, query or "", categories, intents, selected_length)


def selected_ids():
    if "ce_selected_ids" not in st.session_state:
        st.session_state.ce_selected_ids = []
    return st.session_state.ce_selected_ids


def save_ids(frame, ids):
    added = save_evidence(evidence_store(st.session_state), frame, ids)
    st.session_state.ce_selected_ids = sorted(set(selected_ids()) - set(ids))
    st.session_state.ce_selection_revision = st.session_state.get("ce_selection_revision", 0) + 1
    st.toast(f"{added} evidence item(s) saved." if added else "These examples are already saved; no duplicates added.")


def remove_id(query_id):
    remove_evidence(evidence_store(st.session_state), query_id)
    st.session_state.ce_selected_ids = sorted(set(selected_ids()) - {query_id})
    st.session_state.pop("ce_note_" + query_id, None)
    st.session_state.ce_selection_revision = st.session_state.get("ce_selection_revision", 0) + 1


def editor_changed(key, page_ids):
    edits = st.session_state[key].get("edited_rows", {})
    st.session_state.ce_selected_ids = selection_changes(selected_ids(), page_ids, edits)
    for position, values in edits.items():
        if values.get("Select") and 0 <= int(position) < len(page_ids):
            st.session_state.ce_detail = page_ids[int(position)]


def card_selected(key, query_id):
    values = set(selected_ids())
    values.add(query_id) if st.session_state[key] else values.discard(query_id)
    st.session_state.ce_selected_ids = sorted(values)


def evidence_action(frame, query_id, scope):
    if query_id in evidence_store(st.session_state)["items"]:
        st.button("Remove evidence", key=f"{scope}_remove_{query_id}", on_click=remove_id, args=(query_id,), icon=":material/bookmark_remove:")
    else:
        st.button("Save as Evidence", key=f"{scope}_save_{query_id}", on_click=save_ids, args=(frame, [query_id]), icon=":material/bookmark_add:")


def example_card(frame, row, scope):
    with st.container(border=True):
        st.text(row.text)
        st.caption(f"{row.business_category} · {row.intent_display}")
        with st.expander("Query ID"):
            st.code(row.query_id, language=None, wrap_lines=True)
        evidence_action(frame, row.query_id, scope)


def browse_queries(all_frame, filtered):
    if filtered.empty:
        st.info("No queries match your search and filters. Clear search or reset filters to explore more examples.")
        return None
    view, size, sort = st.columns([2, 1, 2])
    with view:
        mode = st.radio("View", ["Table View", "Card View"], horizontal=True, key="ce_view")
    with size:
        page_size = st.selectbox("Rows per page", [10, 25, 50], key="ce_page_size", on_change=reset_page)
    with sort:
        sort_by = st.selectbox("Sort by", ["Source order", "Intent", "Word count", "Customer query"], key="ce_sort", on_change=reset_page)
    pages = max(1, math.ceil(len(filtered) / page_size))
    if st.session_state.get("ce_page", 1) > pages:
        st.session_state.ce_page = 1
    page_number = st.pagination(pages, key="ce_page", max_visible_pages=5)
    page, page_number, _ = paginate(filtered, page_number, page_size, sort_by)
    page_ids = tuple(page.query_id)
    staged = set(selected_ids())
    if mode == "Table View":
        table = pd.DataFrame({"Select": page.query_id.isin(staged), "Query ID": page.query_id,
                              "Customer Query": page.text, "Business Category": page.business_category,
                              "Intent": page.intent_display, "Word Count": page.word_count}).reset_index(drop=True)
        signature = hashlib.sha256("|".join(page_ids).encode()).hexdigest()[:16]
        key = f"ce_editor_{signature}_{st.session_state.get('ce_selection_revision', 0)}"
        st.data_editor(table, hide_index=True, width="stretch", height=min(560, 42 + len(table) * 36), row_height=36,
                       disabled=[column for column in table if column != "Select"], key=key, on_change=editor_changed, args=(key, page_ids),
                       column_config={"Select": st.column_config.CheckboxColumn(width="small"), "Query ID": st.column_config.TextColumn(width="small"),
                                      "Customer Query": st.column_config.TextColumn(width="large"), "Business Category": st.column_config.TextColumn(width="small"),
                                      "Intent": st.column_config.TextColumn(width="medium"), "Word Count": st.column_config.NumberColumn(width="small")})
        st.caption("Tick a query to select it and open its detail below. Sort headers sort this page; Sort by orders all filtered examples before pagination. Full text and full IDs are available in detail.")
    else:
        for row in page.itertuples():
            with st.container(border=True):
                st.text(row.text)
                one, two = st.columns(2)
                with one:
                    pill(row.business_category, "neutral")
                with two:
                    pill(row.intent_display)
                st.caption(f"Query ID: {row.query_id}")
                key = "ce_card_" + row.query_id + "_" + str(st.session_state.get("ce_selection_revision", 0))
                st.checkbox("Select for evidence", value=row.query_id in staged, key=key, on_change=card_selected, args=(key, row.query_id))
                evidence_action(all_frame, row.query_id, "ce_card")
    st.caption(f"Page {page_number} of {pages} · {len(selected_ids()):,} queries selected across pages and filters.")
    st.button("Save Selected Evidence", key="ce_save_selected", on_click=save_ids, args=(all_frame, list(selected_ids())), disabled=not selected_ids(), icon=":material/bookmark_add:")
    if st.session_state.get("ce_detail") not in page_ids:
        st.session_state.ce_detail = None
    query_id = st.selectbox("Inspect a query", page_ids, key="ce_detail", index=None,
                            format_func=lambda value: f"{value[:14]}… · {all_frame.loc[all_frame.query_id.eq(value), 'text'].iloc[0][:65]}", placeholder="Select a query to read its full detail")
    if query_id is None:
        return None
    row = all_frame.loc[all_frame.query_id.eq(query_id)].iloc[0]
    with st.container(border=True):
        st.subheader("Query Detail")
        st.text(row.text)
        st.write(f"**Intent:** {row.intent_display} · **Business category:** {row.business_category} · **Word count:** {row.word_count}")
        st.caption(f"Original intent: {row.category} · Data source: {source_labels()["banking77"]}")
        st.code(row.query_id, language=None, wrap_lines=True)
        evidence_action(all_frame, query_id, "ce_detail")
        st.button("Explore other queries with this intent", key="ce_same_intent", on_click=explore_same_intent, args=(row.category,))
    return row.category


def explore_same_intent(intent):
    reset_explorer_filters()
    st.session_state.ce_intents = [intent]
    st.session_state.ce_tab = "Customer Explorer"


def plot(figure, key, alt):
    st.plotly_chart(figure, theme=None, width="stretch", config=CONFIG, key=key, alt=alt)


def intent_analysis(all_frame, filtered):
    if filtered.empty:
        st.info("No filtered examples are available for intent analysis.")
        return None
    left, right = st.columns([1, 1.2])
    with left:
        with st.container(border=True, key="chart_ce_categories"):
            st.subheader("Business Category Distribution")
            st.caption("ProductIQ's preprocessing grouping of original BANKING77 intents.")
            plot(examples_bar(coverage_distribution(filtered, "business_category"), "business_category"), "ce_category_chart", "Training examples by the existing proposed business category mapping.")
    with right:
        with st.container(border=True, key="chart_ce_intents"):
            st.subheader("Intent Distribution")
            scope = st.selectbox("Show intent coverage", ["Top 10", "Top 20", "All Intents"], key="ce_intent_scope")
            distribution = coverage_distribution(filtered, "intent_display")
            distribution = distribution.head(10 if scope == "Top 10" else 20) if scope != "All Intents" else distribution
            with st.container(height=450, border=False):
                plot(examples_bar(distribution, "intent_display"), "ce_intent_chart", "Original intent training-example counts and shares; not real-world problem frequencies.")
    labels = filtered.drop_duplicates("category").set_index("category").intent_display.to_dict()
    choices = available_intents(filtered)
    if st.session_state.get("ce_drill_intent") not in choices:
        st.session_state.ce_drill_intent = filtered.category.value_counts().index[0]
    st.subheader("Intent Drill-Down")
    intent = st.selectbox("Explore an intent", choices, format_func=lambda value: labels[value], key="ce_drill_intent")
    profile = intent_profile(filtered, intent, 5)
    st.write(f"**{profile['label']}** · {profile['category']} · **{profile['count']:,} examples** ({profile['share']:.2f}% of filtered examples) · **{profile['average_words']:.1f} words** on average")
    with st.expander("Five diverse source examples", expanded=True):
        st.caption("Up to five examples chosen by a deterministic word-overlap diversity heuristic. Near-identical token forms are avoided; this is not representative sampling of customers.")
        for row in profile["examples"].itertuples():
            example_card(all_frame, row, "ce_drill")
    with st.expander("Customer Language Patterns"):
        st.caption(f"Current filtered selection: {len(filtered):,} training examples. Counts describe this dataset only. Negations are retained and original text is unchanged.")
        words, phrases = language_patterns(tuple(filtered.text.dropna()))
        first, second = st.columns(2)
        with first:
            st.markdown("**Meaningful words**")
            plot(pattern_bar(words), "ce_words", "Frequent informative word tokens in the supplied filtered examples.")
        with second:
            st.markdown("**Two-word phrases**")
            plot(pattern_bar(phrases), "ce_phrases", "Contiguous informative phrases, preserving negations.")
    with st.expander("Intent Comparison"):
        if len(choices) < 2:
            st.info("Select more than one intent, or clear intent filters, to compare two different labels.")
        else:
            first, second = st.columns(2)
            if st.session_state.get("ce_compare_a") not in choices:
                st.session_state.ce_compare_a = "card_arrival" if "card_arrival" in choices else choices[0]
            with first:
                a = st.selectbox("First intent", choices, format_func=lambda value: labels[value], key="ce_compare_a")
            others = [value for value in choices if value != a]
            if st.session_state.get("ce_compare_b") not in others:
                st.session_state.ce_compare_b = "card_delivery_estimate" if "card_delivery_estimate" in others else others[0]
            with second:
                b = st.selectbox("Second intent", others, format_func=lambda value: labels[value], key="ce_compare_b")
            profiles = [intent_profile(filtered, value, 3) for value in (a, b)]
            for column, data, scope in zip((first, second), profiles, ("ce_compare_a", "ce_compare_b")):
                with column:
                    st.markdown(f"**{data['label']}**")
                    st.caption(f"{data['category']} · {data['count']:,} examples · {data['average_words']:.1f} words on average")
                    st.write("Common phrases: " + (", ".join(data["phrases"].Term.head(3)) or "No repeated informative phrases"))
                    for row in data["examples"].itertuples():
                        example_card(all_frame, row, scope)
            common = sorted(set(profiles[0]["words"].Term) & set(profiles[1]["words"].Term))
            st.caption(f"Top-word overlap: {len(common)} shared tokens ({', '.join(common) or 'none'}). Lexical overlap is a review signal, not proof that labels describe the same need or should be merged.")
    return intent


def note_changed(query_id, key):
    update_note(evidence_store(st.session_state), query_id, st.session_state[key])


def clear_all_saved():
    if clear_evidence(evidence_store(st.session_state), st.session_state.get("ce_confirm_clear", False)):
        for key in list(st.session_state):
            if key.startswith("ce_note_"):
                st.session_state.pop(key, None)
        st.session_state.ce_confirm_clear = False


def saved_workspace(return_to_explorer=True):
    store = evidence_store(st.session_state)
    st.caption("Evidence and notes are stored for this session only. Download a CSV to retain them for later use. Changing search, filters, tabs, or application pages does not remove saved items.")
    if not store["items"]:
        st.info("No evidence saved yet. Explore customer queries and save examples to support your product discovery.")
        if return_to_explorer:
            st.button("Explore customer queries", on_click=switch_tab, args=("Customer Explorer",), key="ce_return_explorer")
        return
    group, export = st.columns([2, 1])
    with group:
        group_by = st.selectbox("Group evidence by", ["Intent", "Business category", "No grouping"], key="ce_evidence_group")
    with export:
        st.download_button("Download saved evidence CSV", evidence_csv(store), "productiq_saved_evidence.csv", "text/csv", key="ce_download_evidence", on_click="ignore", icon=":material/download:")
    frame = evidence_frame(store)
    grouping = "intent_label" if group_by == "Intent" else "business_category"
    groups = list(frame.groupby(grouping, sort=True)) if group_by != "No grouping" else [("All saved evidence", frame)]
    for label, records in groups:
        with st.expander(f"{label} · {len(records)} saved", expanded=len(groups) == 1):
            for row in records.itertuples():
                with st.container(border=True):
                    st.text(row.original_query)
                    st.caption(f"{row.intent_label} · {row.business_category} · {row.source_dataset}")
                    st.code(row.query_id, language=None, wrap_lines=True)
                    key = "ce_note_" + row.query_id
                    st.text_area("PM research note (optional)", value=row.research_note, key=key, on_change=note_changed, args=(row.query_id, key), max_chars=3000, height=80)
                    st.caption("Notes save when you leave the field.")
                    st.button("Remove evidence", key="ce_saved_remove_" + row.query_id, on_click=remove_id, args=(row.query_id,), icon=":material/bookmark_remove:")
    with st.expander("Clear saved evidence"):
        st.checkbox("Confirm clearing all saved evidence and notes", key="ce_confirm_clear")
        st.button("Clear all saved evidence", on_click=clear_all_saved, disabled=not st.session_state.get("ce_confirm_clear", False), key="ce_clear_all")


def research_panel(filtered, focus):
    if filtered.empty:
        return
    st.subheader("Research Highlights")
    words, phrases = language_patterns(tuple(filtered.text.dropna()))
    with st.container(border=True, key="chart_ce_highlights"):
        st.write(f"This selection contains {len(filtered):,} training examples across {filtered.category.nunique()} original intents and {filtered.business_category.nunique()} existing business categories.")
        if focus in set(filtered.category):
            data = intent_profile(filtered, focus, 1)
            st.write(f"{data['label']} has {data['count']:,} available examples ({data['share']:.2f}% of this filtered selection).")
        if not phrases.empty:
            first = phrases.iloc[0]
            st.write(f"The phrase '{first.Term}' occurs {first.Occurrences:,} times in these supplied examples. Repetitions are occurrences, not unique customers or market demand.")
    st.markdown("**Questions to Investigate — hypotheses, not validated findings**")
    rule, questions = research_questions(focus)
    st.caption(f"Transparent rule: {rule}. Focus: {focus or 'current selection'}.")
    for question in questions:
        st.write("• " + question)
