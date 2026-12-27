"""Reusable session evidence schema for Customer Explorer and a later Prompt 9.

No disk persistence, customer-data transmission, or Product Opportunities logic.
"""
import pandas as pd
from services.safe_export import csv_download
from services.runtime_config import sample_namespace,source_labels

STATE_KEY = "productiq_evidence"
EVIDENCE_COLUMNS = ("query_id", "original_query", "original_intent", "intent_label", "business_category", "source_dataset", "research_note")


def evidence_store(state, dataset_id=None):
    if dataset_id is None:
        source = (state['active_source'] if 'active_source' in state else None) or 'banking77'
        dataset_id = state['uploaded_dataset'].dataset_id if source == 'upload' and 'uploaded_dataset' in state else sample_namespace(source)
    if dataset_id != 'banking77':
        if 'dataset_evidence' not in state:
            state['dataset_evidence'] = {}
        stores = state['dataset_evidence']
        return stores.setdefault(dataset_id, {'schema_version': 1, 'items': {}, 'dataset_id': dataset_id})
    if STATE_KEY not in state:
        state[STATE_KEY] = {"schema_version": 1, "items": {}}
    return state[STATE_KEY]


def save_evidence(store, frame, query_ids, source_name=None):
    source_name=source_name or ('BANKING77' if sample_namespace('banking77')=='banking77' else source_labels()['banking77'])
    wanted = set(query_ids)
    added = 0
    for row in frame.loc[frame.query_id.isin(wanted)].itertuples():
        if row.query_id in store["items"]:
            continue
        store["items"][row.query_id] = {
            "query_id": row.query_id, "original_query": row.text, "original_intent": row.category,
            "intent_label": row.intent_display, "business_category": row.business_category,
            "source_dataset": source_name, "research_note": "",
        }
        added += 1
    return added


def remove_evidence(store, query_id):
    return store["items"].pop(query_id, None) is not None


def update_note(store, query_id, note):
    if query_id in store["items"]:
        store["items"][query_id]["research_note"] = str(note)


def clear_evidence(store, confirmed=False):
    if not confirmed:
        return False
    store["items"].clear()
    return True


def evidence_frame(store):
    return pd.DataFrame(list(store["items"].values()), columns=EVIDENCE_COLUMNS)


def evidence_csv(store):
    return csv_download(evidence_frame(store))
