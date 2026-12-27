"""One structured review workflow with human decisions and explicit manual application."""
from datetime import datetime,timezone
import hashlib
import json
import uuid
import streamlit as st
from services.prd_models import PRD,PRDInputs,SECTION_TITLES
from services.prd_documents import DocumentProblem,latest,local_challenge
from services.llm_service import execute_request
from components.prd_editor import active_document,usage_panel,clear_editor_controls
from components.prd_inputs import confirm_request


def record_decision(item,review_id,index,key):
    review=next(entry for entry in item['reviews'] if entry['review_id']==review_id)
    review['decisions'][str(index)]=st.session_state[key]


def prepare_manual_application(store,identifier,review_id,index,section):
    item=store['documents'][identifier]
    review=next(entry for entry in item['reviews'] if entry['review_id']==review_id)
    if latest(item)['version']!=review['version']:
        return
    findings=review['content']['findings']+review['content']['pre_mortem']
    finding=findings[index]
    clear_editor_controls()
    store.pop('editor_controls',None)
    store['active_id']=identifier
    st.session_state.prd_manual_recommendation={'document_id':identifier,'version':review['version'],'section':section,
        'text':finding['recommended_improvement'],'evidence_ids':finding['evidence_ids']}
    st.session_state.prd_tab='Generate PRD'


def challenger(store,config,dataset):
    st.subheader('AI Product Challenger')
    st.caption('Six review perspectives in one request, not autonomous agents. Reviews never modify a PRD automatically. Schema and citation checks are not factual verification.')
    item=active_document(store)
    if item is None:
        st.info('Create or open a PRD first. Manual templates can be reviewed without an API key.')
        return
    version=latest(item)
    document=PRD.model_validate(version['content'])
    inputs=PRDInputs.model_validate(version['inputs'])
    st.text(f"Reviewing {document.title}, saved version {version['version']}")
    mode=st.radio('Review mode',['Local completeness review','OpenAI product review'],key='prd_review_mode',horizontal=True)
    if mode=='Local completeness review':
        st.caption('This mode uses transparent checklist rules and investigation questions. It is not an AI assessment or a validated product judgment.')
        if st.button('Run Local Review',key='prd_local_review'):
            result=local_challenge(document)
            item['reviews'].append({'review_id':uuid.uuid4().hex,'version':version['version'],'created_at':datetime.now(timezone.utc).isoformat(),
                                   'mode':'Local deterministic checklist','content':result.model_dump(),'usage':None,'decisions':{}})
    elif not config.allow_paid_api:
        st.info('Paid AI calls are disabled. Local completeness review is fully available.')
    elif not config.api_key:
        st.info('An OpenAI key is not configured. Local completeness review is fully available.')
    elif inputs.dataset_id!=dataset.dataset_id or not {entry.record_id for entry in inputs.customer_evidence}<=set(dataset.frame.internal_id):
        st.warning('Selected source IDs are no longer available. Create a new draft with current evidence before sending an AI review.')
    else:
        request,consent,outgoing,redacted_document=confirm_request(config,inputs,'challenge','challenge',document)
        if st.button('Request AI Review',key='prd_ai_review',disabled=not consent or request is None):
            try:
                result,usage=execute_request(config,request,outgoing,consent,redacted_document)
            except DocumentProblem as error:
                st.error(str(error))
            else:
                item['reviews'].append({'review_id':uuid.uuid4().hex,'version':version['version'],'created_at':datetime.now(timezone.utc).isoformat(),
                                       'mode':'OpenAI structured review','content':result.model_dump(),'usage':usage,'decisions':{}})
    if not item['reviews']:
        return
    ids=[review['review_id'] for review in item['reviews']]
    review_id=st.selectbox('Review history',ids,index=None if 'prd_review_history' in st.session_state else len(ids)-1,key='prd_review_history',
                           format_func=lambda key:next(f"Version {review['version']} · {review['mode']} · {review['created_at']}" for review in item['reviews'] if review['review_id']==key))
    if review_id is None:
        st.info('Choose a review to inspect its findings.')
        return
    review=next(entry for entry in item['reviews'] if entry['review_id']==review_id)
    stale=review['version']!=version['version']
    if stale:
        st.warning('This review is for an older saved version. Review the current document before applying recommendations.')
    findings=review['content']['findings']+review['content']['pre_mortem']
    for index,finding in enumerate(findings):
        prefix='Pre-mortem hypothesis · ' if index>=len(review['content']['findings']) else ''
        with st.expander(prefix+finding['severity']+' · '+finding['perspective']+f' · Finding {index+1}'):
            st.text(finding['finding'])
            st.text(finding['explanation'])
            st.text('Supporting evidence or missing information: '+finding['supporting_evidence_or_missing_information'])
            st.text('Recommended improvement: '+finding['recommended_improvement'])
            if finding['evidence_ids']:
                st.caption('Evidence IDs: '+', '.join(finding['evidence_ids']))
            key=f"prd_finding_decision_{review_id}_{index}"
            initial=review['decisions'].get(str(index),'Unreviewed')
            st.selectbox('Decision',['Unreviewed','Accepted','Rejected'],index=None if key in st.session_state else ['Unreviewed','Accepted','Rejected'].index(initial),
                         key=key,on_change=record_decision,args=(item,review_id,index,key))
            target_key=f'prd_finding_target_{review_id}_{index}'
            target=st.selectbox('Section for manual application',list(SECTION_TITLES),index=None if target_key in st.session_state else list(SECTION_TITLES).index('open_questions'),
                                format_func=lambda key:SECTION_TITLES[key],key=target_key)
            st.button('Prepare for Manual Editing',key=f'prd_finding_apply_{review_id}_{index}',disabled=stale or target is None,
                      on_click=prepare_manual_application,args=(store,item['document_id'],review_id,index,target))
            st.caption('This opens an assumption in the editor. Review/edit it and confirm Save Draft to apply it as a new version. Accepting a finding alone never changes the document.')
    usage_panel(review.get('usage'))
