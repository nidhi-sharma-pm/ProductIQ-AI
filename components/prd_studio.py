"""Week 1 PRD Studio orchestration, with manual-first generation and explicit AI consent."""
import streamlit as st
from components.ui import page_header,pill
from services.dataset_manager import current_dataset
from services.prd_documents import DocumentProblem,prd_store,manual_template,save_document
from services.llm_service import settings,execute_request
from components.prd_inputs import input_workspace,confirm_request
from components.prd_editor import editor,library,active_document
from components.prd_challenger import challenger


def preserve_prd_controls():
    # Native widgets on all three tabs stay mounted. Keep committed text across
    # application-page navigation too; file-uploader values cannot be reassigned.
    for key in list(st.session_state):
        if key.startswith(('prd_input_','prd_redacted_','prd_edit_','prd_confirm_','prd_consent_','prd_finding_decision_','prd_finding_target_','prd_request_redactions_')) or key in {
            'prd_tab','prd_selected_evidence','prd_creation_mode','prd_review_mode','prd_review_history',
            'prd_history_choice','prd_library_choice','prd_library_delete_confirm','prd_import_confirm'}:
            st.session_state[key]=st.session_state[key]


def render_prd_studio():
    preserve_prd_controls()
    page_header('PRD Studio','Transform validated product opportunities into clear, actionable product requirements.',section='')
    dataset,error=current_dataset(st.session_state,'prd')
    if dataset is None:
        st.info(error)
        return
    pill(dataset.name)
    st.caption('Session-only drafts · explicit evidence selection · no automatic AI requests. Export structured JSON to keep your work.')
    config=settings(st.secrets)
    if not config.allow_paid_api:
        st.info('Paid AI calls are disabled by the app owner. Manual templates, local review, editing, versions, and exports remain available.')
    elif not config.api_key:
        st.info('No API key configured. Manual templates, editing, local review, version history, import, and exports work now.')
    store=prd_store(st.session_state,dataset.dataset_id)
    generate,review,saved=st.tabs(['Generate PRD','AI Product Challenger','PRD Library'],key='prd_tab',on_change='rerun')
    with generate:
        with st.expander('PRD inputs and generation',expanded=active_document(store) is None):
            inputs=input_workspace(dataset)
            mode=st.radio('Creation mode',['Manual template','OpenAI generation'],key='prd_creation_mode',horizontal=True)
            if inputs is not None:
                if mode=='Manual template':
                    if st.button('Create Manual PRD',key='prd_manual_create',type='primary'):
                        save_document(store,inputs,manual_template(inputs))
                        st.session_state.prd_editor_needs_reset=True
                        st.success('Manual draft created. Unknown sections remain TBD; fill them through the editor.')
                elif not config.allow_paid_api:
                    st.info('Paid AI calls are disabled by the app owner. Choose Manual template to continue.')
                elif not config.api_key:
                    st.info('Configure an OpenAI API key locally to use AI generation. You can switch to Manual template now.')
                else:
                    request,consent,outgoing,_=confirm_request(config,inputs,'generate','generate')
                    st.caption('A fresh document will be created. Existing drafts and versions are never overwritten by generation.')
                    if st.button('Generate AI PRD',key='prd_ai_generate',disabled=not consent or request is None,type='primary'):
                        try:
                            with st.spinner('Generating and checking the selected evidence references…'):
                                result,usage=execute_request(config,request,outgoing,consent)
                                save_document(store,outgoing,result,usage=usage)
                        except DocumentProblem as error:
                            st.error(str(error))
                            st.caption('No automatic retry occurs. After reviewing the request, select Generate AI PRD again to retry explicitly.')
                        else:
                            st.session_state.prd_editor_needs_reset=True
                            st.success('AI draft created. Review its facts, assumptions, and citations before using it.')
        editor(store,config,dataset)
    with review:
        challenger(store,config,dataset)
    with saved:
        library(store,dataset)
