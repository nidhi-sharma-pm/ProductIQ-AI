"""PRD context selection, editable redaction, and fingerprint-bound AI consent."""
import hashlib
import json
import streamlit as st
from services.opportunities import opportunity_store,record_example
from services.evidence import evidence_store
from services.prd_models import PRDInputs,EvidenceInput
from services.prd_documents import DocumentProblem,validate_context,prd_store,redact_context
from services.llm_service import prepare_request

INPUT_LABELS={'product_name':'Product name','feature_name':'Feature name','problem_statement':'Problem statement',
 'target_users':'Target users','business_objective':'Business objective','constraints':'Constraints',
 'additional_context':'Additional context','success_metrics':'Success metrics'}


def clear_input_origin():
    st.session_state.prd_input_opportunity_id=None
    st.session_state.pop('prd_selected_evidence',None)


def load_opportunity(item):
    values={'feature_name':item['title'],'problem_statement':item['customer_problem'],'target_users':item['target_segment'],
            'business_objective':item['business_impact'],'success_metrics':item['success_metric'],
            'additional_context':json.dumps({key:item[key] for key in ('proposed_solution','alternative_solution','potential_root_cause','assumptions','risks')},ensure_ascii=False,indent=2),
            'constraints':'','product_name':''}
    for key,value in values.items():
        st.session_state['prd_input_'+key]=value
    st.session_state.prd_input_opportunity_id=item['opportunity_id']
    st.session_state.prd_selected_evidence=[]
    st.session_state.prd_input_initialized=True
    for key in list(st.session_state):
        if key.startswith('prd_redacted_'):
            del st.session_state[key]


def input_workspace(dataset):
    store=prd_store(st.session_state,dataset.dataset_id)
    for key,value in store.get('input_draft',{}).items():
        if key not in st.session_state:
            st.session_state[key]=value
    opportunities=opportunity_store(st.session_state,dataset.dataset_id)['items']
    approved={key:value for key,value in opportunities.items() if value['status']=='Approved for PRD'}
    handoff=st.session_state.get('productiq_prd_handoffs',{}).get(dataset.dataset_id)
    valid_handoff=handoff and opportunities.get(handoff['opportunity_id'])==handoff['opportunity']
    if valid_handoff and not st.session_state.get('prd_input_initialized'):
        load_opportunity(handoff['opportunity'])
    source=st.radio('Start from',['Approved opportunity','Saved customer evidence','Manual product idea'],
                    index=None if 'prd_input_source' in st.session_state else 0 if valid_handoff else 2,horizontal=True,key='prd_input_source',on_change=clear_input_origin)
    if source=='Approved opportunity':
        if not approved:
            st.info('No approved opportunity in this dataset. Choose saved evidence or a manual idea, or approve one in Product Opportunities.')
        else:
            initial=handoff['opportunity_id'] if valid_handoff else next(iter(approved))
            if st.session_state.get('prd_input_choice') not in approved:
                st.session_state.prd_input_choice=initial
            identifier=st.selectbox('Approved opportunity',list(approved),key='prd_input_choice',format_func=lambda key:approved[key]['title'])
            st.button('Load Approved Opportunity',key='prd_load',on_click=load_opportunity,args=(approved.get(identifier,{}),),disabled=identifier is None,
                      help='Populate PM inputs. No evidence is sent automatically; select and review it below.')
            if valid_handoff:
                with st.expander('Opportunity provenance and input bundle'):
                    st.text(f"{handoff['opportunity_id']} · {dataset.name} · Source revision {handoff['source_revision']}")
                    st.download_button('Download PRD Input Bundle',json.dumps(handoff,ensure_ascii=False,indent=2).encode(),
                                       'productiq_prd_inputs.json','application/json',on_click='ignore',key='prd_bundle_download')
    st.caption('PM inputs and opportunity hypotheses are editable. Loading an opportunity does not validate its proposed solution or forecast.')
    left,right=st.columns(2)
    for index,(field,label) in enumerate(INPUT_LABELS.items()):
        with left if index%2==0 else right:
            if field in ('product_name','feature_name','target_users'):
                st.text_input(label,key='prd_input_'+field)
            else:
                st.text_area(label,key='prd_input_'+field,height=90)
    if 'prd_input_source_label' not in st.session_state:
        st.session_state.prd_input_source_label=dataset.name
    st.text_input('Source label in the AI context (editable)',key='prd_input_source_label',help='Redact identifying source names if needed. Internal record IDs remain for citation checks.')
    candidates={}
    origin=st.session_state.get('prd_input_opportunity_id')
    if origin and origin in approved:
        for group in approved[origin]['evidence']:
            for example in group['examples']:
                candidates[example['record_id']]=example
    frame=dataset.frame
    valid=set(frame.internal_id)
    original=dict(zip(frame.record_id.astype('string'),frame.internal_id)) if 'record_id' in frame else {}
    for item in evidence_store(st.session_state,dataset.dataset_id)['items'].values():
        key=item['query_id'] if item['query_id'] in valid else original.get(item['query_id'])
        if key:
            candidates[key]=record_example(dataset,key)
    options=list(candidates)
    if 'prd_selected_evidence' in st.session_state:
        existing=st.session_state.prd_selected_evidence
        pruned=[key for key in existing if key in candidates]
        if existing!=pruned:
            st.session_state.prd_selected_evidence=pruned
    selected=st.multiselect('Evidence to include (explicit selection, maximum 15)',options,key='prd_selected_evidence',max_selections=15,
                            format_func=lambda key:f"{key[:28]} · {str(candidates[key].get('customer_feedback') or candidates[key].get('category') or 'Structured record')[:65]}")
    if not options:
        st.caption('No saved examples or approved-opportunity examples are available. Manual ideas can still be drafted; supporting evidence remains TBD.')
    evidence=[]
    with st.expander('Review or redact selected customer evidence',expanded=bool(selected)):
        st.caption('Only these selected records and PM inputs can be sent. Edit sensitive text here or remove a selection. Original records remain unchanged. Redaction cannot guarantee anonymization.')
        for key in selected:
            widget='prd_redacted_'+hashlib.sha256(key.encode()).hexdigest()[:20]
            default=json.dumps({field:value for field,value in candidates[key].items() if field!='record_id'},ensure_ascii=False)
            text=st.text_area('Evidence text for '+key,value=default if widget not in st.session_state else None,key=widget,height=100)
            evidence.append(EvidenceInput(record_id=key,text=text or ''))
    inputs=PRDInputs(dataset_id=dataset.dataset_id,dataset_name=st.session_state.prd_input_source_label,
        opportunity_id=origin if origin in approved else None,customer_evidence=evidence,
        **{field:st.session_state.get('prd_input_'+field,'') for field in INPUT_LABELS})
    store['input_draft']={key:st.session_state[key] for key in st.session_state if key.startswith(('prd_input_','prd_redacted_')) or key=='prd_selected_evidence'}
    try:
        validate_context(inputs,dataset.dataset_id,valid)
    except DocumentProblem as error:
        st.caption(str(error))
        return None
    return inputs


def confirm_request(config,inputs,task,scope,document=None,section=None):
    with st.expander('Optional privacy redaction for this request'):
        phrases=st.text_area('Remove these exact phrases (one per line)',key='prd_request_redactions_'+scope,
                            help='Literal, case-sensitive replacements across PM input, evidence text, and the document copy sent for this request. Review the result below; this is not automatic anonymization.')
        st.caption('Matching text becomes [REDACTED]. Original source and citation IDs remain for validation; omit a record when creating a draft if its ID must not be sent.')
    inputs,document=redact_context(inputs,document,phrases.splitlines())
    try:
        request=prepare_request(config,inputs,task,document,section)
    except DocumentProblem as error:
        st.warning(str(error))
        return None,None,inputs,document
    fingerprint_key='prd_consent_hash_'+scope
    consent_key='prd_consent_'+scope
    if st.session_state.get(fingerprint_key)!=request.fingerprint:
        st.session_state[fingerprint_key]=request.fingerprint
        st.session_state[consent_key]=False
    with st.expander('Review exact outgoing AI information',expanded=False):
        st.caption(f'{request.byte_count:,} serialized UTF-8 bytes including instructions/schema. This is a conservative input budget, not a measured token count. No complete dataset, API key, or unrelated saved evidence is included. OpenAI receives the information below only after confirmation and an explicit AI action.')
        st.json(request.preview())
    confirmed=st.checkbox('I reviewed this exact request and authorize sending it to OpenAI',key=consent_key,
                          help='This includes the displayed document/context when reviewing or regenerating. AI usage may incur charges. Changes reset confirmation.')
    return request,request.fingerprint if confirmed else None,inputs,document
