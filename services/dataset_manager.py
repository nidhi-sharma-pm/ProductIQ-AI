"""Session-owned upload registry. Never cache uploaded data globally or write it."""
from dataclasses import dataclass
import pandas as pd
from services.data_loading import load_dataset
from services.dataset_capabilities import detect_capabilities
from services.runtime_config import sample_namespace

SOURCE_LABELS = {'cfpb': 'CFPB Consumer Complaints', 'banking77': 'BANKING77 Customer Queries', 'upload': 'User-Uploaded CSV'}
FILTER_PREFIXES = ('overview_', 'ca_', 'ce_', 'universal_', 'opp_', 'prd_')


@dataclass
class Dataset:
    dataset_id: str
    name: str
    source: str
    raw: pd.DataFrame
    frame: pd.DataFrame
    mapping: dict
    options: dict
    quality: object = None

    @property
    def capabilities(self):
        return detect_capabilities(self.frame, self.options)


def active_source(state, page='overview'):
    return state.get('active_source') or ('banking77' if page == 'explorer' else 'cfpb')


def switch_dataset(state, source):
    if source not in SOURCE_LABELS:
        raise ValueError('Unknown data source.')
    if source == 'upload' and not state.get('uploaded_dataset'):
        raise ValueError('Upload and activate a dataset on Data Sources first.')
    state['active_source'] = source
    for key in list(state):
        if key.startswith(FILTER_PREFIXES):
            del state[key]


def activate_upload(state, raw, validation, name, confirmed_replace=False):
    if not validation.valid:
        raise ValueError('Resolve validation errors before activation.')
    old = state.get('uploaded_dataset')
    if old and old.dataset_id != validation.dataset_id and not confirmed_replace:
        raise ValueError('Confirm replacement; evidence, opportunities, and PRD handoffs for the old upload will be removed. Export opportunities first to retain them.')
    if old and old.dataset_id != validation.dataset_id:
        state.get('dataset_evidence', {}).pop(old.dataset_id, None)
        state.get('productiq_opportunities', {}).pop(old.dataset_id, None)
        state.get('productiq_prd_handoffs', {}).pop(old.dataset_id, None)
        state.get('productiq_prds', {}).pop(old.dataset_id, None)
        state.get('productiq_prd_export_cache', {}).pop(old.dataset_id, None)
    state['uploaded_dataset'] = Dataset(validation.dataset_id, name.strip() or 'Uploaded feedback', 'User-uploaded CSV',
                                       raw.copy(deep=True), validation.frame.copy(deep=True), dict(validation.mapping), dict(validation.options), validation)
    switch_dataset(state, 'upload')


def remove_upload(state, confirmed=False):
    if not confirmed:
        return False
    old = state.pop('uploaded_dataset', None)
    if old:
        state.get('dataset_evidence', {}).pop(old.dataset_id, None)
        state.get('productiq_opportunities', {}).pop(old.dataset_id, None)
        state.get('productiq_prd_handoffs', {}).pop(old.dataset_id, None)
        state.get('productiq_prds', {}).pop(old.dataset_id, None)
        state.get('productiq_prd_export_cache', {}).pop(old.dataset_id, None)
    if state.get('active_source') == 'upload':
        switch_dataset(state, 'cfpb')
    return bool(old)


def sample_dataset(source):
    result = load_dataset(source)
    if result.status != 'Available':
        return None, result.message
    raw = result.frame
    mapping = ({'complaint_id': 'record_id', 'date_received': 'date', 'company': 'company', 'product': 'product', 'issue': 'category',
                'sub_issue': 'subcategory', 'state': 'location', 'submitted_via': 'channel', 'company_response_to_consumer': 'response',
                'complaint_status': 'response_status', 'timely_response_is_timely': 'timely_response'} if source == 'cfpb' else
               {'query_id': 'record_id', 'text': 'customer_feedback', 'category': 'intent', 'business_category': 'category'})
    mapping = {col: field for col, field in mapping.items() if col in raw}
    frame = raw[list(mapping)].rename(columns=mapping).copy()
    namespace=sample_namespace(source)
    frame['internal_id'] = namespace + ':' + frame.record_id.astype('string')
    options = {'status_confirmed': source == 'cfpb', 'timely_validated': source == 'cfpb'}
    if source == 'cfpb':
        from services.data_validation import US_STATES
        frame['location_code'] = frame.location.where(frame.location.isin(US_STATES))
    return Dataset(namespace, result.spec.name if result.spec.is_synthetic else SOURCE_LABELS[source], result.spec.source, raw, frame, mapping, options), ''


def current_dataset(state, page='overview'):
    source = active_source(state, page)
    if source == 'upload':
        data = state.get('uploaded_dataset')
        return data, '' if data else 'Upload and activate a CSV on Data Sources.'
    return sample_dataset(source)


def use_adaptive_page(state, page):
    source = active_source(state, page)
    return source != ('banking77' if page == 'explorer' else 'cfpb')
