"""Professional discovery/backlog UI with explicit PM authorship and evidence review."""
from copy import deepcopy
import json
import pandas as pd
import streamlit as st
from components.ui import pill, kpi_card
from components.opportunity_charts import prioritization_matrix
from services.dataset_manager import current_dataset
from services.evidence import evidence_store
from services.safe_export import csv_download
from services.opportunities import (STATUSES,TEXT_FIELDS,opportunity_store,evidence_catalog,evidence_count,
    save_opportunity,delete_opportunity,priority_score,backlog_table,summary,export_json,export_csv,import_json,create_prd_handoff,evidence_fingerprint)

TABS = ['Discover Opportunities','Opportunity Backlog','Prioritization Matrix']
LABELS = {'opportunity_id':'Opportunity ID','title':'Opportunity Title','category':'Category','evidence_count':'Evidence Count',
          'impact':'Impact','confidence':'Confidence','effort':'Effort','priority_score':'Priority Score','status':'Status','owner':'Owner'}
FIELD_LABELS = {'title':'Opportunity title','customer_problem':'Customer problem','target_segment':'Target customer segment','category':'Category',
 'potential_root_cause':'Potential root cause','proposed_solution':'Proposed solution','alternative_solution':'Alternative solution',
 'customer_benefit':'Expected customer benefit','business_impact':'Expected business impact','success_metric':'Proposed success metric',
 'assumptions':'Assumptions','risks':'Risks','owner':'Owner'}


def start_editor(opportunity_id=None, evidence_ids=None):
    for key in list(st.session_state):
        if key.startswith('opp_form_') or key=='opp_support':
            st.session_state.pop(key,None)
    st.session_state.opp_editor = {'opportunity_id':opportunity_id,'evidence_ids':list(evidence_ids or [])}
    st.session_state.opp_tab = TABS[0]


def display_records(dataset, evidence, key):
    ids = {record_id for item in evidence for record_id in item['record_ids']}
    selected = dataset.frame.loc[dataset.frame.internal_id.isin(ids)]
    if not selected.empty:
        st.dataframe(selected,hide_index=True,width='stretch',key=key+'_table')
        st.download_button('Download supporting records',csv_download(selected),'opportunity_supporting_records.csv','text/csv',on_click='ignore',key=key+'_download')
    missing = ids-set(dataset.frame.internal_id)
    if missing:
        st.warning(f'{len(missing):,} supporting IDs are no longer in the active data. Review the retained snapshots; reselect evidence before approval.')


def evidence_details(dataset, evidence, key, expanded=False):
    if not evidence:
        st.info('No source evidence linked. This is a PM idea requiring validation.')
        return
    st.caption(f'{evidence_count(evidence):,} distinct supporting source rows. Overlapping groups and saved examples are counted once.')
    table = pd.DataFrame([{'Source':item['source_dataset'],'Type':item['field'],'Issue / Intent':item['label'],
                           'Supporting Records':item['record_count'],'Share of Source %':item['share']} for item in evidence])
    st.dataframe(table,hide_index=True,width='stretch')
    with st.expander('Review evidence snapshots and original examples',expanded=expanded):
        for item in evidence:
            st.text(f"{item['field'].title()}: {item['label']} · {item['source_dataset']} · {item['record_count']:,} source rows")
            if item.get('research_note'):
                st.text('PM research note: '+item['research_note'])
            if not item['examples']:
                st.caption('No customer message is available in this group. Use the structured records below; no narrative is invented.')
            for example in item['examples']:
                if example.get('customer_feedback'):
                    st.text(example['customer_feedback'])
                else:
                    st.text(' · '.join(f'{name}: {value}' for name,value in example.items() if value))
        with st.expander('All linked source records'):
            display_records(dataset,evidence,key)


def editor(dataset, store, catalog):
    draft = st.session_state.get('opp_editor')
    if not draft:
        return
    existing = store['items'].get(draft['opportunity_id']) if draft['opportunity_id'] else None
    if draft['opportunity_id'] and existing is None:
        st.session_state.opp_editor = None
        return
    choices = {item['evidence_id']:item for item in (existing or {}).get('evidence',[])}
    choices.update({item['evidence_id']:item for item in catalog})
    defaults = [item['evidence_id'] for item in existing['evidence']] if existing else draft['evidence_ids']
    with st.container(border=True,key='opp_editor_panel'):
        st.subheader('Edit Opportunity' if existing else 'Create Opportunity')
        st.caption('Observed source data stays separate from your assumptions, proposed solutions, and estimates. Required: title and customer problem.')
        selected = st.multiselect('Supporting evidence',list(choices),default=None if 'opp_support' in st.session_state else defaults,key='opp_support',on_change=reset_evidence_review,
                                 format_func=lambda value:f"{choices[value]['field'].title()} · {choices[value]['label']} · {choices[value]['record_count']:,} source rows")
        evidence = [choices[value] for value in selected]
        fingerprint = evidence_fingerprint(evidence)
        if st.session_state.get('opp_form_evidence_hash') != fingerprint:
            st.session_state.opp_form_evidence_hash = fingerprint
            reset_evidence_review()
        evidence_details(dataset,evidence,'opp_form_evidence')
        values = existing or {}
        with st.form('opp_opportunity_form'):
            st.markdown('**Problem framing · PM interpretation**')
            title = st.text_input('Opportunity title',value=values.get('title',''),key='opp_form_title',max_chars=20000)
            problem = st.text_area('Customer problem',value=values.get('customer_problem',''),key='opp_form_problem',help='Explain the problem supported by the linked evidence. Do not treat a hypothesis as a proven cause.')
            a,b = st.columns(2)
            target = a.text_input('Target customer segment',value=values.get('target_segment',''),key='opp_form_target',help='PM-defined segment; the supplied dataset may not identify unique people.')
            category = b.text_input('Category',value=values.get('category',''),key='opp_form_category',help='Your backlog category. It does not relabel the original dataset.')
            fields = {'title':title,'customer_problem':problem,'target_segment':target,'category':category}
            with st.expander('Assumptions, potential cause, and risks'):
                st.caption('PM hypotheses to investigate; these are not observed facts.')
                for field in ('potential_root_cause','assumptions','risks'):
                    fields[field] = st.text_area(FIELD_LABELS[field],value=values.get(field,''),key='opp_form_'+field)
            with st.expander('Proposed solutions and success measures'):
                st.caption('Ideas to test. No solution, benefit, or business impact is inferred from frequency.')
                for field in ('proposed_solution','alternative_solution','customer_benefit','business_impact','success_metric'):
                    fields[field] = st.text_area(FIELD_LABELS[field],value=values.get(field,''),key='opp_form_'+field)
            with st.expander('Prioritization · PM estimates',expanded=True):
                st.caption('Adapted impact-confidence-effort framework: Priority Score = (Impact × Confidence) / Effort. Higher impact/confidence increases the score; higher effort lowers it. This supports a decision and does not replace judgment.')
                st.caption('Impact: 1 minimal benefit → 5 significant customer/business benefit. Confidence: 1 weak support → 5 strong validated evidence. Effort: 1 very low → 5 very high implementation effort.')
                cols = st.columns(3)
                for col,field in zip(cols,('impact','confidence','effort')):
                    fields[field] = col.number_input(field.title(),1,5,value=values.get(field) or 1,key='opp_form_'+field)
                use_scores = st.checkbox('Use these scores as my PM estimates',value=values.get('priority_score') is not None,key='opp_form_use_scores',help='Leave unchecked to keep this opportunity unscored. Frequency does not set confidence or effort.')
                if not use_scores:
                    fields.update(impact=None,confidence=None,effort=None)
            a,b = st.columns(2)
            fields['owner'] = a.text_input('Owner',value=values.get('owner',''),key='opp_form_owner')
            fields['status'] = b.selectbox('Status',STATUSES,index=STATUSES.index(values.get('status','Discovered')),key='opp_form_status')
            reviewed = st.checkbox('I reviewed all linked supporting evidence before PRD approval',key='opp_form_reviewed',help='Open all linked source records above. Approval requires source evidence and this explicit confirmation; it does not imply the solution or assumptions are validated.')
            save,cancel = st.columns([1,3])
            submitted = save.form_submit_button('Save Opportunity',type='primary',width='stretch')
            cancelled = cancel.form_submit_button('Cancel',width='content')
        if cancelled:
            st.session_state.opp_editor = None
            st.rerun()
        if submitted:
            try:
                saved = save_opportunity(store,dataset,fields,evidence,draft['opportunity_id'],reviewed)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state.opp_selected = saved['opportunity_id']
                st.session_state.opp_editor = None
                st.session_state.opp_tab = TABS[1]
                st.session_state.opp_notice = 'Opportunity saved.'
                st.rerun()


def discover(dataset,catalog):
    st.subheader('Discover Opportunities')
    st.caption('Choose saved examples, a supplied issue/category/intent, or create a manual product idea. No customer demand or cause is generated.')
    methods = ['Saved Evidence','Categories and Issues','Customer Intents','Manual Idea']
    initial = 0 if any(item['kind']=='record' for item in catalog) else 1 if any(item['field'] in ('category','subcategory') for item in catalog) else 2 if any(item['field']=='intent' for item in catalog) else 3
    method = st.radio('Discover from',methods,index=initial,horizontal=True,key='opp_discover_method')
    if method=='Manual Idea':
        st.info('Start with a PM hypothesis. Link source evidence before approving it for PRD.')
        st.button('Create Manual Opportunity',key='opp_manual_create',on_click=start_editor)
        return
    kinds = ['record'] if method=='Saved Evidence' else ['category','subcategory'] if method=='Categories and Issues' else ['intent']
    items = [item for item in catalog if (item['kind'] if method=='Saved Evidence' else item['field']) in kinds]
    if not items:
        st.info('No saved evidence for this dataset yet. Save examples in Customer Explorer, choose another discovery source, or enter a manual idea.' if method=='Saved Evidence' else 'This dataset has no usable fields for this discovery source. Choose another source or enter a manual idea.')
        if method=='Saved Evidence':
            st.caption('Collections are dataset-specific. Choose the original source in Active Dataset if your saved examples belong elsewhere.')
            if dataset.capabilities['feedback']['available']:
                st.page_link('pages/customer_explorer.py',label='Open Customer Explorer',icon=':material/manage_search:')
            else:
                st.caption('This source has no customer feedback messages. Use its available categories/issues or intents, or enter a manual idea.')
        return
    query = st.text_input('Find evidence groups',key='opp_discover_search',help='Literal case-insensitive matches in supplied labels; not semantic search.')
    shown = [item for item in items if query.casefold() in item['label'].casefold()]
    table = pd.DataFrame([{'Source':item['source_dataset'],'Type':item['field'],'Issue / Intent':item['label'],'Supporting Records':item['record_count'],'Share of Source %':item['share']} for item in shown])
    with st.container(height=300,border=False):
        st.dataframe(table,hide_index=True,width='stretch')
    lookup = {item['evidence_id']:item for item in items}
    key='opp_discover_selection'
    if key in st.session_state:
        current = [value for value in st.session_state[key] if value in lookup]
        if current != st.session_state[key]:
            st.session_state[key]=current
    selected = st.multiselect('Select supporting evidence',list(lookup),key=key,
                              format_func=lambda value:f"{lookup[value]['label']} · {lookup[value]['record_count']:,} source rows")
    if selected:
        evidence_details(dataset,[lookup[value] for value in selected],'opp_discovery_records')
        labels = ', '.join(lookup[value]['label'] for value in selected[:3])
        st.caption(f'Investigation prompt: What problem is expressed in {labels}, and what additional evidence would validate an improvement? This is a rule-based research question, not a validated opportunity.')
    st.button('Create Opportunity from Evidence',type='primary',disabled=not selected,key='opp_from_evidence',on_click=start_editor,args=(None,selected))


def confirm_delete(store,identifier):
    if delete_opportunity(store,identifier,st.session_state.get('opp_confirm_delete',False)):
        st.session_state.opp_selected = None
        st.session_state.opp_confirm_delete = False
        st.session_state.opp_editor = None
        for dataset_id,payload in list(st.session_state.get('productiq_prd_handoffs',{}).items()):
            if payload['opportunity_id']==identifier:
                del st.session_state.productiq_prd_handoffs[dataset_id]
        st.session_state.opp_notice = 'Opportunity deleted.'


def reset_evidence_review():
    st.session_state.opp_form_reviewed = False


def reset_delete_confirmation():
    st.session_state.opp_confirm_delete = False


def handoff(store,identifier):
    try:
        create_prd_handoff(st.session_state,store,identifier)
    except ValueError as error:
        st.error(str(error))
        return
    # Register the destination page before requesting navigation. This also
    # avoids a callback racing page-registry initialization on a new rerun.
    st.session_state.opp_prd_redirect = True


def backlog(dataset,store):
    st.subheader('Opportunity Backlog')
    if not store['items']:
        st.info('Your backlog is empty. Link source evidence or create a manual idea to start.')
        return
    search = st.text_input('Search opportunities',key='opp_backlog_search',help='Literal matches across title, ID, category, and owner.')
    a,b,c = st.columns([2,2,2])
    statuses = a.multiselect('Statuses',STATUSES,key='opp_backlog_statuses')
    categories = b.multiselect('Backlog categories',sorted({item['category'] for item in store['items'].values() if item['category']}),key='opp_backlog_categories')
    sort = c.selectbox('Sort by',['Priority Score','Impact','Confidence','Effort','Evidence Count','Opportunity Title','Status'],key='opp_backlog_sort')
    reverse = st.checkbox('Descending order',value=True,key='opp_backlog_descending')
    field = {value:key for key,value in LABELS.items()}[sort]
    table = backlog_table(store,search,statuses,categories,field,reverse)
    st.caption(f'{len(table):,} of {len(store["items"]):,} opportunities. Unscored items sort last; score inputs are PM estimates.')
    st.dataframe(table.rename(columns=LABELS),hide_index=True,width='stretch',column_config={'Priority Score':st.column_config.NumberColumn(format='%.2f')})
    if table.empty:
        st.info('No opportunities match these filters. Clear search or broaden the filters.')
        return
    ids = list(table.opportunity_id)
    if st.session_state.get('opp_selected') not in ids:
        st.session_state.opp_selected = ids[0]
        reset_delete_confirmation()
    identifier = st.selectbox('Opportunity details',ids,key='opp_selected',on_change=reset_delete_confirmation,format_func=lambda value:f"{value} · {store['items'][value]['title']}")
    item = store['items'][identifier]
    with st.container(border=True):
        st.subheader(item['title'])
        st.caption(f"{identifier} · {item['dataset_name']} · {item['status']} · Owner: {item['owner'] or 'Unassigned'}")
        st.text('Customer problem · PM framing: '+item['customer_problem'])
        st.text('Target segment · PM framing: '+(item['target_segment'] or 'Not supplied'))
        score = item['priority_score']
        st.caption(f"Priority Score = ({item['impact']} × {item['confidence']}) / {item['effort']} = {score:.2f}" if score is not None else 'Unscored: PM estimates have not been confirmed.')
        evidence_details(dataset,item['evidence'],'opp_backlog_records')
        with st.expander('PM hypotheses, solutions, and success measures'):
            for field in ('potential_root_cause','proposed_solution','alternative_solution','customer_benefit','business_impact','success_metric','assumptions','risks'):
                st.text(FIELD_LABELS[field]+': '+(item[field] or 'Not supplied'))
        a,b = st.columns([1,3])
        a.button('Edit Opportunity',key='opp_edit',on_click=start_editor,args=(identifier,))
        b.button('Create PRD',key='opp_create_prd',on_click=handoff,args=(store,identifier),disabled=item['status']!='Approved for PRD',icon=':material/description:',help='Open PRD Studio with this approved opportunity. Review/redact inputs and choose manual or explicitly consented AI generation.')
        with st.expander('Delete opportunity'):
            st.warning('This removes the opportunity from this session. Export it first if you need to retain it. The source dataset and Customer Explorer evidence are unchanged.')
            st.checkbox('Confirm deletion of this opportunity',key='opp_confirm_delete')
            st.button('Delete Opportunity',disabled=not st.session_state.get('opp_confirm_delete'),key='opp_delete',on_click=confirm_delete,args=(store,identifier))


def matrix(store):
    st.subheader('Prioritization Matrix')
    st.caption('X = effort, Y = impact. Bubble size reflects distinct supporting source rows with a visible minimum and a maximum for readability. Color represents status. Group volume is not validated demand or confidence. Labels divide at score 3; points on a divider are borderline, not an automatic recommendation.')
    scored = [item for item in store['items'].values() if item['priority_score'] is not None]
    if scored:
        st.plotly_chart(prioritization_matrix(scored),key='opp_matrix',theme=None,width='stretch',alt='PM-estimated impact versus effort, source-evidence bubble sizes, and opportunity status')
    else:
        st.info('Add confirmed PM scores to an opportunity to place it on the matrix.')
    st.caption('Quick Wins: higher impact/lower effort. Major Projects: higher impact/higher effort. Fill-ins: lower impact/lower effort. Reconsider: lower impact/higher effort. This is decision support; validate assumptions and constraints.')
    ranked = backlog_table(store)
    if not ranked.empty:
        st.dataframe(ranked.rename(columns=LABELS),hide_index=True,width='stretch',key='opp_ranked_table')
    with st.expander('High-priority definition'):
        st.caption('The default operational threshold is 9. It is a configurable PM rule, not a measured customer outcome. High-priority KPI counts all statuses with a score at or above this threshold, including Deferred; use backlog filters for workflow decisions.')
        threshold = st.number_input('High-priority score threshold',1.0,25.0,value=float(store['high_priority_threshold']),step=.5,key='opp_threshold')
        if st.button('Apply threshold',key='opp_apply_threshold'):
            store['high_priority_threshold'] = threshold
            st.rerun()


def transfers(dataset,store):
    if st.session_state.get('opp_show_export'):
        with st.container(border=True):
            st.markdown('**Export Opportunities**')
            st.caption('JSON restores all opportunity fields and evidence snapshots. CSV is spreadsheet-safe for review. Downloads may contain customer evidence; store them privately.')
            st.download_button('Download Opportunities JSON',export_json(store,dataset),'productiq_opportunities.json','application/json',on_click='ignore',key='opp_json_download')
            st.download_button('Download Opportunities CSV',export_csv(store),'productiq_opportunities.csv','text/csv',on_click='ignore',key='opp_csv_download')
    with st.expander('Restore opportunities from an export'):
        st.caption('Use a ProductIQ JSON export for this same dataset. Import is explicit, session-only, and validates source evidence. Original source data must be selected first. Other datasets are rejected.')
        upload = st.file_uploader('Opportunity JSON export',type=['json'],max_upload_size=20,key='opp_import_file')
        replace = st.checkbox('Replace matching opportunity IDs after reviewing the export',key='opp_import_replace')
        if st.button('Import Opportunities',disabled=upload is None,key='opp_import_button'):
            try:
                count = import_json(store,dataset,upload.getvalue(),replace)
            except (ValueError,KeyError,TypeError,AttributeError,RecursionError):
                st.error('Import could not be completed. Check that this is a valid ProductIQ JSON export for the active dataset, source evidence still matches, scores are valid, and replacement is confirmed for matching IDs. Nothing was imported.')
            else:
                for key in ('opp_selected','opp_editor','opp_threshold'):
                    st.session_state.pop(key,None)
                st.session_state.opp_notice = f'{count} opportunities restored. PM hypotheses, scores, and approvals are imported user judgments, not independently validated findings.'
                st.rerun()


def toggle_export():
    st.session_state.opp_show_export = not st.session_state.get('opp_show_export',False)


def render_opportunities():
    if st.session_state.pop('opp_prd_redirect',False):
        st.switch_page('pages/prd_studio.py')
    dataset,error = current_dataset(st.session_state,'opportunities')
    title,create,export = st.columns([4,1.6,1.8],vertical_alignment='center')
    with title:
        st.title('Product Opportunities')
        st.caption('Turn customer problems into prioritized product opportunities backed by evidence.')
    with create:
        st.button('Create Opportunity',type='primary',key='opp_create',on_click=start_editor,width='stretch',icon=':material/add:',disabled=dataset is None)
    with export:
        st.button('Export Opportunities',key='opp_export',on_click=toggle_export,width='stretch',icon=':material/download:',disabled=dataset is None)
    if dataset is None:
        st.info(error)
        st.page_link('pages/data_sources.py',label='Open Data Sources',icon=':material/database:')
        return
    pill(dataset.name)
    if dataset.dataset_id.startswith('demo_'):
        st.caption('Entirely synthetic demonstration records, not real customer evidence, training statistics, or market demand.')
    else:
        st.caption('BANKING77: counts are training dataset distributions, not market demand or unique customers. Categories are ProductIQ groupings.' if dataset.dataset_id=='banking77' else 'CFPB: counts are complaint records, not unique customers or population-adjusted rates. Narratives are unavailable in this source.' if dataset.dataset_id=='cfpb' else 'Counts describe uploaded source rows, not unique customers or validated demand. Only supplied fields are used.')
    st.caption('Opportunities and evidence are session-only and isolated by dataset. Export JSON to retain and restore your work; no data is permanently saved or sent to external APIs.')
    store = opportunity_store(st.session_state,dataset.dataset_id)
    totals = summary(store)
    specs = [('records','Total Opportunities',totals['total'],'For the active dataset'),('progress','Opportunities Under Review',totals['review'],'Status: Under Review'),
             ('rating','High-Priority Opportunities',totals['high'],f"Confirmed PM score ≥ {store['high_priority_threshold']:g}"),('evidence','Approved for PRD',totals['approved'],'Approved with reviewed source evidence')]
    for col,(icon,label,value,help_text) in zip(st.columns(4),specs):
        with col:
            kpi_card(icon,label,f'{value:,}',help_text,help_text)
    if st.session_state.get('opp_notice'):
        st.success(st.session_state.pop('opp_notice'))
    transfers(dataset,store)
    catalog = evidence_catalog(dataset,evidence_store(st.session_state,dataset.dataset_id))
    editor(dataset,store,catalog)
    if not store['items'] and not st.session_state.get('opp_editor'):
        st.info('No opportunities yet. Start with saved customer evidence, explore supplied categories or intents, or create a manual idea. Nothing is generated automatically.')
    discover_tab,backlog_tab,matrix_tab = st.tabs(TABS,key='opp_tab',on_change='rerun')
    with discover_tab:
        discover(dataset,catalog)
    with backlog_tab:
        backlog(dataset,store)
    with matrix_tab:
        matrix(store)
