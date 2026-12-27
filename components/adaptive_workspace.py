"""Capability-driven views for explicit cross-sample selection and custom CSVs."""
from html import escape
import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components.ui import page_header, pill, kpi_card
from components.charts import figure_base
from components.complaint_charts import local_basemap
from services.dataset_manager import current_dataset
from services.data_validation import present
from services.dataset_capabilities import detect_capabilities
from services.customer_explorer import compute_language_patterns
from services.evidence import evidence_store, save_evidence, remove_evidence, update_note, clear_evidence, evidence_frame, evidence_csv
from services.safe_export import csv_download
from utils.theme import TEAL


def distribution(frame, field):
    values = frame[field].astype('string').fillna('Not recorded')
    table = values.value_counts().rename_axis('Value').reset_index(name='Records')
    table['Share %'] = 100 * table.Records / len(frame) if len(frame) else 0
    return table


def bar(table, label, key):
    if table.empty:
        st.caption('No usable values for this selection.')
        return
    chart = table.head(20).iloc[::-1]
    figure = go.Figure(go.Bar(y=[escape(str(value)) for value in chart.iloc[:,0]], x=chart.iloc[:,1], orientation='h', marker_color=TEAL,
                             hovertemplate='%{y}<br>%{x:,} records<extra></extra>'))
    figure_base(figure)
    figure.update_layout(height=max(280, len(chart)*27+55))
    st.plotly_chart(figure, theme=None, width='stretch', key=key, alt=label)
    st.caption('Charts show up to 20 groups; the table includes every group.')
    with st.expander('View all values'):
        st.dataframe(table, hide_index=True, width='stretch')


def reset_generic_filters():
    for key in list(st.session_state):
        if key.startswith('universal_filter_'):
            del st.session_state[key]
    st.session_state.universal_page = 1


def generic_filters(dataset, prefix):
    frame = dataset.frame
    cap = dataset.capabilities
    selected = frame.copy()
    if cap['feedback']['available']:
        text = st.text_input('Search feedback or supplied intents', key='universal_filter_search', type='search', placeholder='Search customer feedback...', help='Case-insensitive literal partial matches; no semantic search.')
        if text.strip():
            mask = selected.customer_feedback.str.contains(text.strip(), regex=False, case=False, na=False)
            if 'intent' in selected:
                mask |= selected.intent.str.contains(text.strip(), regex=False, case=False, na=False)
            selected = selected.loc[mask]
    filter_fields = [field for field in ('company','category','subcategory','intent','rating') if cap.get(field, {}).get('available')]
    if filter_fields:
        with st.expander('Filter records', expanded=True):
            cols = st.columns(min(3, len(filter_fields)))
            for index, field in enumerate(filter_fields):
                with cols[index % len(cols)]:
                    scope = selected if field == 'intent' else frame
                    choices = sorted(scope[field].dropna().unique())
                    key = 'universal_filter_' + field
                    if key in st.session_state:
                        old = st.session_state[key]
                        valid = [value for value in old if value in choices]
                        if old != valid:
                            st.session_state[key] = valid
                    values = st.multiselect(field.replace('_',' ').title(), choices, key=key)
                    if values:
                        selected = selected.loc[selected[field].isin(values)]
    if cap['date']['available']:
        low, high = frame.date.min().date(), frame.date.max().date()
        dates = st.date_input('Date range (UTC)', (low, high), min_value=low, max_value=high, key='universal_filter_dates')
        if len(dates) != 2:
            st.warning('Choose both a start and end date.')
            return selected.iloc[:0]
        if dates != (low, high):
            selected = selected.loc[selected.date.dt.date.between(*dates)]
        st.caption('Undated/invalid-date records remain in the full-date view; narrowing dates excludes them.')
    st.button('Reset filters', key=prefix+'_reset', on_click=reset_generic_filters)
    st.caption(f'Showing {len(selected):,} of {len(frame):,} records · {dataset.name}')
    return selected


def adaptive_kpis(frame, cap):
    cards = [('Total Records', f'{len(frame):,}', 'Rows, not unique customers or market demand')]
    if cap['feedback']['available']:
        cards.append(('Available Customer Feedback', f'{int(present(frame.customer_feedback).sum()):,}', 'Non-empty supplied messages'))
    if cap['category']['available']:
        cards.append(('Unique Categories', str(frame.category.nunique()), 'Supplied categories'))
    if cap['intent']['available']:
        cards.append(('Unique Intents', str(frame.intent.nunique()), 'Supplied intent labels'))
    if cap['rating']['available']:
        cards.insert(1, ('Average Rating', f'{frame.rating.mean():.2f}' if frame.rating.notna().any() else '—', 'Valid ratings on the confirmed supplied scale'))
    if cap['company']['available']:
        cards.append(('Companies Analyzed', str(frame.company.nunique()), 'Distinct supplied company values'))
    if cap['timely']['available']:
        known = frame.timely_response.dropna()
        cards.insert(1, ('Timely Response Rate', f'{100*known.mean():.2f}%' if len(known) else '—', f'{len(known):,} recognized flags; unknowns excluded'))
    for col, (label, value, help_text) in zip(st.columns(min(4,len(cards))), cards[:4]):
        icon = {'Total Records':'records', 'Available Customer Feedback':'feedback', 'Unique Categories':'issues',
                'Unique Intents':'intents','Average Rating':'rating','Companies Analyzed':'companies','Timely Response Rate':'timely'}[label]
        with col:
            kpi_card(icon, label, value, help_text, help_text)


def adaptive_analysis(dataset, frame, prefix):
    cap = detect_capabilities(frame, dataset.options)
    fields = [field for field in ('category','subcategory','intent','rating','response_status','location','sentiment') if field in frame and
              (cap['response']['available'] if field == 'response_status' else cap.get(field, {}).get('available'))]
    for offset in range(0, len(fields), 2):
        for col, field in zip(st.columns(2), fields[offset:offset+2]):
            with col, st.container(border=True):
                st.subheader(('Supplied Sentiment' if field == 'sentiment' else field.replace('_',' ').title()) + ' Distribution')
                bar(distribution(frame, field), field + ' distribution', prefix+'_'+field)
    if cap['date']['available']:
        with st.container(border=True):
            st.subheader('Monthly Record Trends')
            dated = frame.loc[frame.date.notna()]
            counts = dated.groupby(dated.date.dt.strftime('%Y-%m')).size()
            span = pd.period_range(counts.index.min(), counts.index.max(), freq='M').astype(str)
            counts = counts.reindex(span, fill_value=0)
            figure = go.Figure(go.Scatter(x=counts.index, y=counts.values, mode='lines+markers', line_color=TEAL))
            figure_base(figure)
            st.plotly_chart(figure, key=prefix+'_monthly', theme=None, width='stretch', alt='Records per observed UTC month')
            st.caption('Boundary months and selected partial months may be incomplete. Missing or invalid dates are excluded; interior months are not certified complete.')
            source_dates = dataset.frame.date.dropna()
            first, last = source_dates.min().strftime('%Y-%m'), source_dates.max().strftime('%Y-%m')
            eligible = counts.loc[(counts.index > first) & (counts.index < last)]
            selected_dates = st.session_state.get('universal_filter_dates')
            if selected_dates and len(selected_dates) == 2:
                eligible = eligible.loc[[pd.Timestamp(month).date() >= selected_dates[0] and (pd.Timestamp(month)+pd.offsets.MonthEnd()).date() <= selected_dates[1] for month in eligible.index]]
            if len(eligible) >= 2:
                previous, latest = eligible.iloc[-2:]
                st.caption(f'Latest two eligible observed months: {eligible.index[-2]} ({previous:,}) → {eligible.index[-1]} ({latest:,}). ' +
                           (f'Change: {100*(latest-previous)/previous:+.1f}%.' if previous >= 20 else 'Baseline below 20: percentage growth is not ranked.'))
            else:
                st.caption('Period comparison requires two eligible full interior months.')
    if cap['company_comparison']['available']:
        with st.expander('Company Comparison', expanded=True):
            st.caption('Record volumes are not service-quality rankings or population-adjusted rates.')
            bar(distribution(frame,'company'), 'Company record counts', prefix+'_companies')
            if cap['category']['available']:
                table = pd.crosstab(frame.category, frame.company, normalize='columns').mul(100).round(2)
                st.caption('Category shares within each company (%)')
                st.dataframe(table, width='stretch')
    if cap['map']['available']:
        geometry = local_basemap()
        if geometry:
            supported = {feature['id'] for feature in geometry['features']}
            mapped = frame.loc[frame.location_code.isin(supported)]
            counts = mapped.location_code.value_counts()
            if len(counts):
                figure = go.Figure(go.Choroplethmap(geojson=geometry, featureidkey='id', locations=counts.index, z=counts.values,
                    colorscale=[[0,'#DDF4F0'],[1,TEAL]], hovertemplate='%{location}: %{z:,} records<extra></extra>', colorbar_title='Records'))
                figure.update_layout(map=dict(style='white-bg', center=dict(lat=38,lon=-97),zoom=2.3),height=350,margin=dict(l=0,r=0,t=0,b=0))
                st.plotly_chart(figure, key=prefix+'_map', width='stretch', alt='Records by confirmed US state code; local geometry only')
                st.caption(f'{len(mapped):,} records mapped; {len(frame)-len(mapped):,} missing or outside the local 50-state geometry, including DC. All locations remain in the distribution table.')
            else:
                st.info('No selected locations match the local 50-state map. Review the location distribution table, which retains every location.')
        else:
            st.info('The local map boundary file is unavailable. Locations remain available in the distribution table.')
    with st.expander('Feature availability'):
        for capability in cap.values():
            if not capability['available']:
                st.caption(capability['reason'])


def evidence_adapter(dataset, frame):
    result = pd.DataFrame(index=frame.index)
    result['query_id'] = frame.internal_id
    result['text'] = frame.customer_feedback if 'customer_feedback' in frame else pd.NA
    result['category'] = frame.intent if 'intent' in frame else pd.NA
    result['intent_display'] = result.category
    result['business_category'] = frame.category if 'category' in frame else pd.NA
    return result


def save_generic(dataset, ids):
    save_evidence(evidence_store(st.session_state, dataset.dataset_id), evidence_adapter(dataset, dataset.frame), ids, dataset.name)
    st.toast('Evidence saved for this dataset.')


def generic_note(dataset_id, query_id, key):
    update_note(evidence_store(st.session_state, dataset_id), query_id, st.session_state[key])


def remove_generic(dataset_id, query_id):
    remove_evidence(evidence_store(st.session_state, dataset_id), query_id)


def clear_generic(dataset_id):
    clear_evidence(evidence_store(st.session_state, dataset_id), st.session_state.get('universal_confirm_clear',False))
    st.session_state.universal_confirm_clear = False
    for key in list(st.session_state):
        if key.startswith('universal_note_'):
            del st.session_state[key]


def select_generic_tab(name):
    st.session_state.universal_tab = name


def generic_saved(dataset, return_to_explorer=True):
    store = evidence_store(st.session_state, dataset.dataset_id)
    st.caption(f'{len(store["items"]):,} saved for {dataset.name}. Evidence and notes are session-only. Download to keep a copy. Other datasets have separate collections.')
    if not store['items']:
        st.info('No evidence saved yet. Explore customer messages and save examples to support product discovery.')
        if return_to_explorer:
            st.button('Return to Customer Explorer', key='universal_return_explorer', on_click=select_generic_tab, args=('Customer Explorer',))
        return
    grouping = st.selectbox('Group saved evidence by', ['None','Intent','Category'], key='universal_group_evidence')
    st.download_button('Download Saved Evidence', evidence_csv(store), 'saved_evidence.csv','text/csv',on_click='ignore')
    table = evidence_frame(store)
    groups = [('All evidence',table)] if grouping == 'None' else table.groupby('intent_label' if grouping == 'Intent' else 'business_category',dropna=False,sort=False)
    for label, group in groups:
        with st.expander(str(label) if pd.notna(label) else 'Not supplied', expanded=True):
            for row in group.itertuples():
                st.text(row.original_query)
                st.caption(f'{row.query_id} · {row.source_dataset}')
                key = 'universal_note_' + row.query_id
                st.text_area('Research note', value=row.research_note, key=key, on_change=generic_note, args=(dataset.dataset_id,row.query_id,key))
                st.button('Remove evidence', key='universal_remove_'+row.query_id, on_click=remove_generic, args=(dataset.dataset_id,row.query_id))
    with st.expander('Clear saved evidence'):
        st.checkbox('Confirm clearing all evidence for this dataset',key='universal_confirm_clear')
        st.button('Clear All Saved Evidence', disabled=not st.session_state.get('universal_confirm_clear'), on_click=clear_generic,args=(dataset.dataset_id,))


def generic_browse(dataset, frame):
    if not dataset.capabilities['feedback']['available']:
        st.info('Add a customer feedback column to explore individual customer messages.')
        return
    messages = frame.loc[present(frame.customer_feedback)]
    if messages.empty:
        st.info('No non-empty feedback matches the current filters.')
        return
    mode, size = st.columns([2,1])
    view = mode.radio('View', ['Table View','Card View'], horizontal=True,key='universal_view')
    count = size.selectbox('Rows per page',[10,25,50],key='universal_page_size')
    sort = st.selectbox('Sort records by',['Source order','Feedback length'],key='universal_sort')
    if sort == 'Feedback length':
        messages = messages.assign(_length=messages.customer_feedback.str.len()).sort_values(['_length','internal_id']).drop(columns='_length')
    pages = max(1,math.ceil(len(messages)/count))
    if st.session_state.get('universal_page',1) > pages:
        st.session_state.universal_page = 1
    number = st.pagination(pages,key='universal_page',max_visible_pages=5)
    page = messages.iloc[(number-1)*count:number*count]
    if view == 'Table View':
        columns = [field for field in ('customer_feedback','category','intent','rating','date','internal_id') if field in page]
        st.dataframe(page[columns].rename(columns=lambda field:field.replace('_',' ').title()), hide_index=True,width='stretch')
    else:
        for row in page.itertuples():
            with st.container(border=True):
                st.text(row.customer_feedback)
                st.caption(row.internal_id)
                st.button('Save as Evidence',key='universal_card_save_'+row.internal_id,on_click=save_generic,args=(dataset,[row.internal_id]))
    old = st.session_state.get('universal_selected',[])
    # Keep selections even when filters hide them; the full dataset remains the choice source.
    valid_ids = set(dataset.frame.internal_id)
    allowed = list(dict.fromkeys([*page.internal_id, *(value for value in old if value in valid_ids)]))
    labels = dataset.frame.set_index('internal_id').customer_feedback.to_dict()
    selected = st.multiselect('Select evidence (retained across pages and filters)',allowed,key='universal_selected',format_func=lambda value:str(labels[value])[:90],help='Choose from this page plus previously selected examples. Selections are temporary until saved. Evidence IDs are scoped to this dataset.')
    st.button('Save Selected Evidence',disabled=not selected,key='universal_save_selected',on_click=save_generic,args=(dataset,selected))
    query = st.selectbox('Inspect a query',list(page.internal_id),index=None,key='universal_detail',format_func=lambda value:str(labels[value])[:90])
    if query:
        row = messages.loc[messages.internal_id.eq(query)].iloc[0]
        st.text(row.customer_feedback)
        st.dataframe(row.to_frame('Value').astype('string'),width='stretch')
        st.button('Save as Evidence',key='universal_detail_save',on_click=save_generic,args=(dataset,[query]))
    lengths = messages.customer_feedback.str.split().str.len()
    st.caption(f'Feedback length: average {lengths.mean():.1f} words · minimum {lengths.min()} · maximum {lengths.max()}.')
    with st.expander('Customer Language Patterns'):
        # Deliberately uncached: uploaded customer text must never enter global caches.
        words, phrases = compute_language_patterns(tuple(messages.customer_feedback))
        for col, table, title in zip(st.columns(2),[words,phrases],['Words','Two-word phrases']):
            with col:
                st.markdown('**'+title+'**')
                st.dataframe(table.head(15),hide_index=True,width='stretch')
        st.caption('Occurrences in supplied examples only. Negations are retained; no sentiment or intent is generated.')


def generic_intents(frame):
    if 'intent' not in frame or not present(frame.intent).any():
        st.info('Intent analysis requires a supplied intent column. Subcategory is not treated as intent.')
        return
    choices = sorted(frame.intent.dropna().unique())
    selected = st.selectbox('Explore an intent',choices,key='universal_intent_detail')
    group = frame.loc[frame.intent.eq(selected)]
    st.write(f'{len(group):,} examples · {100*len(group)/len(frame):.2f}% of filtered records')
    if 'customer_feedback' in group:
        for text in group.customer_feedback.dropna().drop_duplicates().head(5):
            st.text(text)
    with st.expander('Intent Comparison'):
        if len(choices) < 2:
            st.info('Select at least two intents to compare their supplied examples.')
        else:
            a = st.selectbox('First intent',choices,key='universal_compare_a')
            b = st.selectbox('Second intent',[value for value in choices if value != a],key='universal_compare_b')
            for col, intent in zip(st.columns(2),[a,b]):
                with col:
                    group = frame.loc[frame.intent.eq(intent)]
                    st.write(f'**{intent}** · {len(group):,} records')
                    if 'customer_feedback' in group:
                        text = group.loc[present(group.customer_feedback),'customer_feedback']
                        st.caption(f'{text.str.split().str.len().mean():.1f} words on average' if len(text) else 'No feedback text')
                        for example in text.drop_duplicates().head(3):
                            st.text(example)
    st.caption('Labels and examples are supplied data. Counts do not establish real-world demand or explain behavior.')


def render_adaptive(page):
    title = {'overview':'Overview','complaints':'Complaint Analytics','explorer':'Customer Explorer'}[page]
    page_header(title,'Explore the information available in your selected dataset.',section='')
    dataset, error = current_dataset(st.session_state,page)
    if dataset is None:
        st.info(error)
        return
    source, action = st.columns([4,1.5],vertical_alignment='center')
    with source:
        pill(dataset.name)
        st.caption('Source: '+dataset.source+' · Rows remain separate from every other dataset.')
    if page == 'explorer':
        with action:
            store = evidence_store(st.session_state,dataset.dataset_id)
            st.button(f'Saved Evidence ({len(store["items"]):,})',key='universal_saved_button',on_click=select_generic_tab,args=('Saved Evidence',),width='stretch',icon=':material/bookmarks:')
    frame = generic_filters(dataset,page)
    if frame.empty:
        st.info('No records match these filters. Reset filters to explore the dataset.')
        # Saved evidence remains accessible even with no matching records.
        with st.expander('Saved Evidence'):
            generic_saved(dataset, return_to_explorer=False)
        return
    adaptive_kpis(frame,detect_capabilities(frame,dataset.options))
    if page == 'explorer':
        explorer, analysis, saved = st.tabs(['Customer Explorer','Intent Analysis','Saved Evidence'],key='universal_tab',on_change='rerun')
        with explorer:
            generic_browse(dataset,frame)
        with analysis:
            adaptive_analysis(dataset,frame,'universal_analysis')
            generic_intents(frame)
        with saved:
            generic_saved(dataset)
    else:
        adaptive_analysis(dataset,frame,'universal_'+page)
        with st.expander('Underlying Records'):
            st.dataframe(frame.head(500),hide_index=True,width='stretch')
            st.caption('Preview shows up to 500 records; download includes all filtered standardized rows.')
            st.download_button('Download Filtered Records',csv_download(frame),'filtered_records.csv','text/csv',on_click='ignore')
