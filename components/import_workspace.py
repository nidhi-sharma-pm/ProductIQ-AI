"""Four-step upload UI. Drafts never replace an active dataset implicitly."""
import hashlib
import pandas as pd
import streamlit as st
from components.ui import page_header, pill
from components.dataset_controls import use_source
from services.csv_ingestion import read_csv_upload, ImportProblem, ENCODINGS, DELIMITERS
from services.standard_schema import FIELDS, suggest_mapping
from services.data_validation import validate_data
from services.dataset_manager import sample_dataset, active_source, activate_upload, remove_upload
from services.safe_export import csv_download

STEPS = ['Upload', 'Map Columns', 'Validate', 'Activate']


def template():
    messages = [
        ('The delivery tracking link did not update.', 'Delivery', 'track_order', 2),
        ('Checkout was simple and quick.', 'Checkout', 'complete_purchase', 5),
        ('Where can I find my refund status?', 'Refunds', 'track_refund', 3),
        ('Please let me change notification times.', 'Notifications', 'change_preferences', 4),
        ('The app closes when I open my orders.', 'Reliability', 'report_crash', 1),
        ('I need to correct my shipping address.', 'Account', 'update_address', 3),
        ('The search results helped me find the right item.', 'Search', 'find_product', 5),
        ('Can I export my monthly invoices?', 'Billing', 'download_invoice', 4),
        ('The size guide is difficult to read.', 'Product details', 'view_size_guide', 2),
        ('I would like a reminder when this is in stock.', 'Availability', 'request_restock_alert', 4),
    ]
    return pd.DataFrame([{'record_id': f'SYNTHETIC-{i:03}', 'customer_feedback': text,
                          'date': f'2026-06-{i:02}', 'company': 'Synthetic Shop A' if i % 2 else 'Synthetic Shop B',
                          'product': 'Synthetic Shopping App', 'category': category, 'intent': intent,
                          'rating': rating, 'response_status': 'Open' if i % 2 else 'Closed'}
                         for i, (text, category, intent, rating) in enumerate(messages, 1)])


def step_to(step):
    st.session_state.import_step = step


def reset_mapping():
    for key in list(st.session_state):
        if key.startswith('import_map_') or key.startswith('import_accept_'):
            del st.session_state[key]
    st.session_state.pop('import_validation', None)


def activate_draft(raw, validation, name):
    try:
        activate_upload(st.session_state, raw, validation, name, st.session_state.get('import_replace', False))
    except ValueError as error:
        st.session_state.import_error = str(error)
        return
    st.session_state.source_choice = 'upload'
    st.session_state.import_step = 4


def remove_current():
    if remove_upload(st.session_state, st.session_state.get('import_remove_confirm', False)):
        st.session_state.source_choice = st.session_state.get('active_source')
        for key in list(st.session_state):
            if key.startswith('import_'):
                st.session_state.pop(key, None)


def preserve_import_controls():
    # Keep editable choices across wizard steps and page navigation. File uploader
    # state is intentionally excluded; its parsed draft has separate session storage.
    exact = {'import_name', 'import_dayfirst', 'import_date_format', 'import_bounded',
             'import_rating_min', 'import_rating_max', 'import_rating_confirmed',
             'import_status_confirmed', 'import_location_kind', 'import_encoding',
             'import_delimiter', 'import_limit'}
    for key in list(st.session_state):
        if key in exact or key.startswith(('import_map_', 'import_accept_', 'import_expected_')):
            st.session_state[key] = st.session_state[key]


def dataset_cards():
    st.subheader('Available Datasets')
    sources = [('cfpb', *sample_dataset('cfpb')), ('banking77', *sample_dataset('banking77'))]
    if st.session_state.get('uploaded_dataset'):
        sources.append(('upload', st.session_state.uploaded_dataset, ''))
    for col, (source, dataset, error) in zip(st.columns(len(sources)), sources):
        with col, st.container(border=True):
            st.markdown('**' + (dataset.name if dataset else source.upper()) + '**')
            if not dataset:
                st.info(error)
                continue
            pill('Active' if st.session_state.get('active_source') == source else 'Page default' if not st.session_state.get('active_source') and source != 'upload' else 'Inactive', 'neutral')
            st.caption('Fictional demonstration records; not real CFPB/BANKING77 data.' if dataset.dataset_id.startswith('demo_') else 'Labelled training queries; not market demand.' if source == 'banking77' else 'Consumer financial complaints; not population incidence.' if source == 'cfpb' else 'Your session-only customer feedback dataset.')
            st.write(f'{len(dataset.frame):,} records · {len(dataset.raw.columns):,} original columns')
            st.caption('Source: ' + dataset.source)
            with st.expander('View Details'):
                st.text('Available columns: ' + ', '.join(dataset.raw.columns))
                st.dataframe(dataset.raw.head(10), hide_index=True)
            st.button('Use Dataset', key='import_use_' + source, on_click=use_source, args=(source,), width='stretch')
    if st.session_state.get('uploaded_dataset'):
        with st.expander('Remove uploaded dataset'):
            st.warning('Removing this upload also removes its saved evidence, notes, opportunities, PRD drafts, and PRD handoff. Export opportunities first to retain them. The sample datasets will remain.')
            st.checkbox('Confirm removal of the upload and its evidence', key='import_remove_confirm')
            st.button('Remove Uploaded Dataset', disabled=not st.session_state.get('import_remove_confirm'), on_click=remove_current)


def upload_step():
    st.info('Keep sensitive customer information out of uploads. Files stay in this session and are not sent to external services. No permanent copy is saved.')
    st.download_button('Download Sample Template', csv_download(template()), 'productiq_synthetic_template.csv', 'text/csv', on_click='ignore')
    st.caption('The template contains 10 synthetic examples. Additional fields are optional; supply at least feedback, category, subcategory, intent, or rating.')
    with st.expander('Import options'):
        limit = st.number_input('File size limit (MB)', min_value=1, max_value=100, value='min' if 'import_limit' in st.session_state else 20, key='import_limit')
        encoding = st.selectbox('Text encoding', list(ENCODINGS), key='import_encoding')
        delimiter = st.selectbox('Column separator', list(DELIMITERS), key='import_delimiter')
    upload = st.file_uploader('Upload a CSV', type=['csv'], max_upload_size=int(limit), key='import_file', help='UTF-8 (including BOM), comma, semicolon, or tab. Legacy encoding can be chosen in Import options.')
    if upload is None and 'import_raw' not in st.session_state:
        st.caption('Choose a CSV with column names in the first row, review the suggested mapping, validate it, then activate it.')
        return
    if upload is not None:
        data = upload.getvalue()
        fingerprint = hashlib.sha256(data).hexdigest()
        try:
            parsed = read_csv_upload(data, upload.name, limit, encoding, delimiter)
        except ImportProblem as error:
            st.error(str(error))
            return
        revision = (fingerprint, encoding, delimiter)
        if st.session_state.get('import_revision') != revision:
            reset_mapping()
            st.session_state.import_revision = revision
        st.session_state.import_raw = parsed.frame
        st.session_state.import_source_id = fingerprint
        st.session_state.import_file_summary = f'{upload.name} · {parsed.size / 1024:.1f} KB · {len(parsed.frame):,} rows · {len(parsed.frame.columns)} columns · {parsed.encoding} · separator: ' + {',':'comma',';':'semicolon','\t':'tab'}[parsed.delimiter]
    raw = st.session_state.import_raw
    st.caption(st.session_state.get('import_file_summary', 'Current session draft'))
    name_default = {} if 'import_name' in st.session_state else {'value':upload.name.removesuffix('.csv') if upload else 'Uploaded feedback'}
    st.text_input('Dataset name', key='import_name', **name_default)
    st.text('Detected columns: ' + ', '.join(raw.columns))
    st.dataframe(raw.head(10), hide_index=True, width='stretch')
    st.button('Continue to Map Columns', type='primary', on_click=step_to, args=(1,))


def mapping_step(raw):
    st.caption('Review each source column. Suggestions needing review must be accepted or changed before validation. Unmapped columns remain in the original data.')
    suggestions = suggest_mapping(raw)
    mapping, unresolved = {}, []
    options = ['Unmapped', 'Ignored', *FIELDS]
    with st.container(height=520, border=False):
        for index, column in enumerate(raw.columns):
            item = suggestions[column]
            with st.container(border=True):
                a, b = st.columns([2, 2])
                with a:
                    st.text(column)
                    st.text('Examples: ' + ' | '.join(raw[column].dropna().astype(str).head(3).str.slice(0, 100)))
                with b:
                    choice = st.selectbox('Maps to', options, index=None if f'import_map_{index}' in st.session_state else options.index(item['field']) if item['field'] else 0,
                                          key=f'import_map_{index}', format_func=lambda value: value.replace('_', ' ').title(), help='\n\n'.join(f'{key}: {value}' for key, value in FIELDS.items()))
                    changed = choice != (item['field'] or 'Unmapped')
                    status = choice if choice in {'Unmapped', 'Ignored'} else 'Manually Mapped' if changed else item['status']
                    if status == 'Suggested — Review Required':
                        accepted = st.checkbox('Accept this suggestion', key=f'import_accept_{index}')
                        if not accepted:
                            unresolved.append(column)
                        else:
                            status = 'Manually Mapped'
                    st.caption(status + ' · ' + item['reason'])
                    if choice in FIELDS:
                        mapping[column] = choice
                        st.caption(FIELDS[choice])
    st.session_state.import_mapping = mapping
    collisions = len(set(mapping.values())) != len(mapping)
    if collisions:
        st.error('Two columns map to the same field. Change or ignore one of them.')
    st.caption('Unmapped columns: ' + (', '.join(col for col in raw if col not in mapping) or 'None'))
    st.button('Reset mappings', on_click=reset_mapping)
    st.button('Back to Upload', on_click=step_to, args=(0,))
    if st.button('Validate Data', type='primary', disabled=bool(unresolved) or collisions):
        st.session_state.import_step = 2
        st.rerun()


def interpretation_options(mapping):
    options = {}
    fields = set(mapping.values())
    with st.expander('Confirm dates, ratings, and field meanings', expanded=True):
        if 'date' in fields:
            preference = st.selectbox('Dates such as 04/05/2026 mean', ['Choose if ambiguous', '4 May (day first)', 'April 5 (month first)'], key='import_dayfirst')
            options['dayfirst'] = None if preference.startswith('Choose') else preference.startswith('4 May')
            options['date_format'] = st.text_input('Exact date format (optional)', placeholder='For example: %d/%m/%Y', key='import_date_format')
        if 'rating' in fields:
            st.caption('Review the original scores. Ratings may use any numeric scale; 1–5 is not assumed.')
            bounded = st.checkbox('Use a known minimum and maximum', key='import_bounded')
            if bounded:
                a,b = st.columns(2)
                low = a.number_input('Minimum score', value='min' if 'import_rating_min' in st.session_state else 0.0, key='import_rating_min')
                high = b.number_input('Maximum score', value='min' if 'import_rating_max' in st.session_state else 10.0, key='import_rating_max')
                options['rating_bounds'] = (low, high)
            options['rating_confirmed'] = st.checkbox('I confirm the supplied numeric rating scale' + (' and its bounds' if bounded else ' (bounds are not specified)'), key='import_rating_confirmed')
        if 'response_status' in fields:
            options['status_confirmed'] = st.checkbox('I confirm these values describe response/workflow status', key='import_status_confirmed')
        if 'location' in fields:
            options['location_kind'] = st.selectbox('Location values represent', ['Other / not confirmed', 'US state codes'], key='import_location_kind')
        with st.expander('Check expected labels (optional)'):
            st.caption('If your source has a known list of labels, enter one per line. Other values will be flagged for review, not removed. No industry label list is assumed.')
            expected = {}
            for field in sorted(fields & {'category','subcategory','intent','response_status','sentiment','priority'}):
                values = st.text_area('Expected ' + field.replace('_',' ') + ' values', key='import_expected_'+field)
                if values.strip():
                    expected[field] = [value.strip() for value in values.splitlines() if value.strip()]
            options['expected_values'] = expected
    return options


def validation_step(raw):
    mapping = st.session_state.import_mapping
    options = interpretation_options(mapping)
    validation = validate_data(raw, mapping, st.session_state.import_source_id, options)
    st.session_state.import_validation = validation
    st.subheader('Data Quality Summary')
    missing = int(validation.fields['Missing values'].sum()) if len(validation.fields) else 0
    for col, label, value in zip(st.columns(4), ['Total Records','Mapped Columns','Missing Values','Records Requiring Review'],
                                [len(raw), len(mapping), missing, int(validation.review.sum())]):
        with col, st.container(border=True):
            st.metric(label, f'{value:,}')
    st.caption('Missing Values counts empty cells in mapped fields. Review counts unique rows with at least one warning/error. Original values and all rows are retained.')
    st.dataframe(validation.fields, hide_index=True, width='stretch')
    st.dataframe(validation.findings, hide_index=True, width='stretch')
    report = pd.concat([validation.fields.assign(Section='Field quality'), validation.findings.assign(Section='Validation checks')], ignore_index=True)
    st.download_button('Download Data Quality Report', csv_download(report), 'data_quality_report.csv', 'text/csv', on_click='ignore')
    with st.expander('Standardized data preview', expanded=True):
        st.dataframe(validation.frame.head(10), hide_index=True, width='stretch')
    if not validation.valid:
        st.error('Resolve the blocking errors above before activation. Warnings allow activation and keep affected records.')
    st.button('Back to Map Columns', on_click=step_to, args=(1,))
    st.button('Continue to Activate', type='primary', disabled=not validation.valid, on_click=step_to, args=(3,))


def activation_step(raw):
    result = st.session_state.get('import_validation')
    if result is None or not result.valid:
        st.warning('Validate this dataset first.')
        st.button('Return to Validate', on_click=step_to, args=(2,))
        return
    from services.dataset_capabilities import detect_capabilities
    st.write(f"**{st.session_state.get('import_name', 'Uploaded feedback')}** · {len(raw):,} records")
    st.text('Mapped fields: ' + ', '.join(result.mapping.values()))
    warnings = result.findings.loc[result.findings.Status.eq('Warning')]
    st.caption(f'{len(warnings)} data quality warning types. No records will be deleted.')
    if not warnings.empty:
        with st.expander('Review warnings'):
            st.dataframe(warnings, hide_index=True)
    available, unavailable = st.columns(2)
    for key, capability in detect_capabilities(result.frame, result.options).items():
        with available if capability['available'] else unavailable:
            st.caption(('Available: ' + key.replace('_',' ')) if capability['available'] else capability['reason'])
    old = st.session_state.get('uploaded_dataset')
    replacing = old is not None and old.dataset_id != result.dataset_id
    if replacing:
        st.warning('Replacing the upload removes the previous uploaded dataset, saved evidence/notes, opportunities, PRD drafts, and PRD handoff. Export opportunities first to retain them. Original sample datasets remain available.')
        st.checkbox('Confirm replacement and removal of previous upload evidence', key='import_replace')
    st.button('Back to Validate', on_click=step_to, args=(2,))
    st.button('Activate Dataset', type='primary', disabled=replacing and not st.session_state.get('import_replace'),
              on_click=activate_draft, args=(raw, result, st.session_state.get('import_name','Uploaded feedback')))
    if st.session_state.get('import_error'):
        st.error(st.session_state.pop('import_error'))


def render_data_sources():
    preserve_import_controls()
    page_header('Data Sources', 'Connect your customer feedback data and turn it into actionable product insights.', section='')
    dataset_cards()
    st.subheader('Upload New Dataset')
    step = st.session_state.get('import_step', 0)
    st.progress(min(step + 1, 4) / 4, text=' → '.join(('✓ ' if index < step else '') + name for index, name in enumerate(STEPS)))
    if step == 4:
        st.success('Dataset activated. All relevant pages now use your selected source.')
        st.page_link('pages/dashboard.py', label='Go to Overview', icon=':material/dashboard:')
        st.button('Start another import', on_click=step_to, args=(0,))
    elif step == 0:
        upload_step()
    elif 'import_raw' not in st.session_state:
        st.info('Choose a CSV first.')
        st.button('Return to Upload', on_click=step_to, args=(0,))
    elif step == 1:
        mapping_step(st.session_state.import_raw)
    elif step == 2:
        validation_step(st.session_state.import_raw)
    else:
        activation_step(st.session_state.import_raw)
