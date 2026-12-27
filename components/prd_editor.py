"""Versioned section editing, preview, import/export, and dataset-scoped library."""
import json
import hashlib
import pandas as pd
import streamlit as st
from services.prd_models import PRD,PRDInputs,Statement,SECTION_TITLES,BASES
from services.prd_documents import (DocumentProblem,latest,save_document,delete_document,duplicate_document,
                                  completeness,to_markdown,to_docx,export_draft,import_draft)
from services.llm_service import execute_request
from components.prd_inputs import confirm_request


def clear_editor_controls():
    for key in list(st.session_state):
        if key.startswith(('prd_edit_','prd_confirm_','prd_candidate_')):
            del st.session_state[key]
    st.session_state.pop('prd_history_choice',None)


def open_document(store,identifier):
    store['active_id']=identifier
    clear_editor_controls()
    store.pop('editor_controls',None)
    st.session_state.prd_library_delete_confirm=False
    st.session_state.prd_tab='Generate PRD'


def duplicate_current(store,identifier):
    copy=duplicate_document(store,identifier)
    st.session_state.prd_library_choice=copy['document_id']
    st.session_state.prd_library_delete_confirm=False
    clear_editor_controls()
    store.pop('editor_controls',None)
    st.session_state.prd_tab='Generate PRD'


def delete_current(store,identifier):
    dataset_id=store['documents'].get(identifier,{}).get('dataset_id')
    if delete_document(store,identifier,st.session_state.get('prd_library_delete_confirm',False)):
        st.session_state.prd_library_delete_confirm=False
        clear_editor_controls()
        store.pop('editor_controls',None)
        for key in ('prd_section_candidate','prd_manual_recommendation'):
            pending=st.session_state.get(key)
            if pending and pending.get('document_id')==identifier:
                st.session_state.pop(key,None)
        st.session_state.get('productiq_prd_export_cache',{}).pop(dataset_id,None)


def active_document(store):
    return store['documents'].get(store.get('active_id'))


def usage_panel(usage):
    if not usage:
        return
    with st.expander('AI Usage'):
        labels={'model':'Model','input_tokens':'Input tokens','output_tokens':'Output tokens','total_tokens':'Total tokens',
                'response_time_seconds':'Response time (seconds)','estimated_cost_usd':'Estimated API cost (USD)',
                'validation_status':'Validation status','prompt_version':'Prompt version'}
        st.dataframe(pd.DataFrame([{'Measure':label,'Value':str(usage.get(key)) if usage.get(key) is not None else 'Unavailable / not configured'} for key,label in labels.items()]),hide_index=True,width='stretch')
        if usage.get('pricing_basis'):
            st.caption(usage['pricing_basis'])
        st.caption('Schema/citation checks do not guarantee factual accuracy. No token counts or costs are invented.')


def downloads(item,prefix):
    version=latest(item)
    document=PRD.model_validate(version['content'])
    inputs=PRDInputs.model_validate(version['inputs'])
    # Session-local, content-keyed export reuse. Never cache customer drafts globally.
    if 'productiq_prd_export_cache' not in st.session_state:
        st.session_state.productiq_prd_export_cache={}
    cache=st.session_state.productiq_prd_export_cache.setdefault(item['dataset_id'],{})
    signature=hashlib.sha256(json.dumps(version,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    cached=cache.get(signature)
    if cached is None:
        cached={'markdown':to_markdown(document,inputs),'word':None,'error':None}
        try:
            cached['word']=to_docx(document,inputs)
        except DocumentProblem as error:
            cached['error']=str(error)
        cache[signature]=cached
        while len(cache)>4:
            del cache[next(iter(cache))]
    with st.expander('Preview and export document'):
        st.code(cached['markdown'],language='markdown',wrap_lines=True)
        st.download_button('Export Markdown',cached['markdown'].encode('utf-8'),'productiq_prd.md','text/markdown',on_click='ignore',key=prefix+'_md')
        if cached['error']:
            st.warning(cached['error'])
        else:
            st.download_button('Export Word',cached['word'],'productiq_prd.docx','application/vnd.openxmlformats-officedocument.wordprocessingml.document',on_click='ignore',key=prefix+'_docx')
        st.download_button('Export Structured Draft',export_draft(item),'productiq_prd_draft.json','application/json',on_click='ignore',key=prefix+'_json')


def editor(store,config,dataset):
    item=active_document(store)
    if item is None:
        return
    if st.session_state.pop('prd_editor_needs_reset',False):
        clear_editor_controls()
        store.pop('editor_controls',None)
    else:
        for key,value in store.get('editor_controls',{}).items():
            if key not in st.session_state:
                st.session_state[key]=value
    version=latest(item)
    inputs=PRDInputs.model_validate(version['inputs'])
    document=PRD.model_validate(version['content'])
    manual=st.session_state.pop('prd_manual_recommendation',None)
    if manual and manual['document_id']==item['document_id'] and manual['version']==version['version']:
        clear_editor_controls()
        st.session_state.prd_edit_section=manual['section']
        st.session_state.prd_edit_entry=-1
        st.session_state.prd_edit_seed=manual
    st.subheader('PRD Editor')
    st.caption(f"{item['document_id']} · Version {version['version']} · {version['status']} · Session only. Save changes before they appear in preview, export, or AI review.")
    check=completeness(document)
    st.metric('Completeness',f"{check['percentage']:.0f}%",help='Meaningful presence of 10 checklist items; not factual accuracy, product success probability, or validated quality.')
    with st.expander('Completeness checklist'):
        st.dataframe(pd.DataFrame([{'Item':label,'Status':'Present' if done else 'Needs content','Suggestion':'' if done else 'Replace TBD/empty content with specific PM framing or reviewed evidence.'} for label,done in check['checks'].items()]),hide_index=True,width='stretch')
    with st.expander('Document sections'):
        for field,title in SECTION_TITLES.items():
            with st.expander(title):
                for entry in getattr(document,field):
                    st.text(entry.text)
                    st.caption(entry.basis+(' · Evidence: '+', '.join(entry.evidence_ids) if entry.evidence_ids else ''))
    section=st.selectbox('Section to edit',list(SECTION_TITLES),format_func=lambda key:SECTION_TITLES[key],key='prd_edit_section')
    if section is None:
        st.info('Choose a section to edit the document.')
        return
    entries=getattr(document,section)
    option=st.selectbox('Entry to edit',list(range(len(entries)))+[-1],format_func=lambda value:'Add new entry' if value==-1 else f'{value+1}. {entries[value].text[:70]}',key='prd_edit_entry')
    if option is None:
        st.info('Choose an entry or Add new entry.')
        return
    signature=f"{item['document_id']}:{version['version']}:{section}:{option}"
    if st.session_state.get('prd_edit_signature')!=signature:
        st.session_state.prd_edit_signature=signature
        entry=entries[option] if option!=-1 else Statement(text='',basis='Assumption',evidence_ids=[])
        st.session_state.prd_edit_text=entry.text
        st.session_state.prd_edit_basis=entry.basis
        st.session_state.prd_edit_ids=entry.evidence_ids
        st.session_state.prd_confirm_save=False
        seed=st.session_state.pop('prd_edit_seed',None)
        if seed:
            st.session_state.prd_edit_text=seed['text']
            st.session_state.prd_edit_basis='Assumption'
            st.session_state.prd_edit_ids=seed['evidence_ids']
            st.info('Recommendation prepared for manual editing. It has not changed the document; review it and confirm Save Draft.')
    st.text_area('Entry text',key='prd_edit_text',height=150)
    st.selectbox('Information basis',BASES,key='prd_edit_basis',help='Evidence means a selected source record supports the statement. PM input and assumptions are not validated facts.')
    allowed=[entry.record_id for entry in inputs.customer_evidence]
    st.multiselect('Evidence references',allowed,key='prd_edit_ids')
    st.caption('Citations must come from this draft’s selected evidence. To add new evidence, create a new draft with reviewed inputs.')
    title=st.text_input('Document title',value=None if 'prd_edit_title' in st.session_state else document.title,key='prd_edit_title')
    status=st.selectbox('Document status',['Draft','Ready for Review','Reviewed'],index=None if 'prd_edit_status' in st.session_state else ['Draft','Ready for Review','Reviewed'].index(version['status']),key='prd_edit_status')
    confirmed=st.checkbox('Save changes as a new version; keep the previous version',key='prd_confirm_save')
    if st.button('Save Draft',key='prd_save_draft',type='primary'):
        try:
            content=document.model_copy(deep=True)
            content.title=title
            replacement=Statement(text=st.session_state.prd_edit_text,basis=st.session_state.prd_edit_basis,evidence_ids=st.session_state.prd_edit_ids)
            items=list(getattr(content,section))
            if option==-1: items.append(replacement)
            else: items[option]=replacement
            setattr(content,section,items)
            save_document(store,inputs,content,item['document_id'],confirmed,status)
        except (DocumentProblem,ValueError) as error:
            st.error(str(error) if isinstance(error,DocumentProblem) else 'Check the edited section and selected references.')
        else:
            st.session_state.prd_editor_needs_reset=True
            st.rerun()
    if option!=-1:
        with st.expander('Remove this section entry'):
            remove_confirm=st.checkbox('Confirm removal in a new version',key='prd_confirm_remove_entry')
            if st.button('Remove Entry',disabled=not remove_confirm,key='prd_remove_entry'):
                content=document.model_copy(deep=True)
                setattr(content,section,[entry for index,entry in enumerate(entries) if index!=option])
                save_document(store,inputs,content,item['document_id'],True,status)
                st.session_state.prd_editor_needs_reset=True
                st.rerun()
    with st.expander('Version history'):
        history=st.selectbox('Saved version',list(range(1,len(item['versions'])+1)),key='prd_history_choice')
        if history is None:
            st.info('Choose a saved version to inspect its history.')
            return
        prior=item['versions'][history-1]
        st.caption(f"Saved {prior['saved_at']} · {prior['status']}")
        st.code(to_markdown(PRD.model_validate(prior['content']),PRDInputs.model_validate(prior['inputs'])),language='markdown',wrap_lines=True)
        restore=st.checkbox('Restore this content as a new version',key='prd_confirm_restore')
        if st.button('Restore Version',disabled=not restore,key='prd_restore'):
            save_document(store,PRDInputs.model_validate(prior['inputs']),PRD.model_validate(prior['content']),item['document_id'],True,prior['status'])
            st.session_state.prd_editor_needs_reset=True
            st.rerun()
    with st.expander('Regenerate selected section'):
        st.caption('Only the selected section will be proposed. The current document and its saved context are included in the outgoing preview. A returned candidate never changes the draft automatically.')
        if not config.allow_paid_api:
            st.info('Paid AI calls are disabled. You can edit every section manually.')
        elif not config.api_key:
            st.info('Configure an API key to regenerate sections. Manual editing works now.')
        elif inputs.dataset_id!=dataset.dataset_id or not {entry.record_id for entry in inputs.customer_evidence}<=set(dataset.frame.internal_id):
            st.warning('Selected source IDs are no longer available. Create a new draft with current evidence before requesting regeneration.')
        else:
            request,consent,outgoing,redacted_document=confirm_request(config,inputs,'section','section',document,section)
            if st.button('Request Section Candidate',disabled=not consent or request is None,key='prd_regenerate'):
                try:
                    result,usage=execute_request(config,request,outgoing,consent,redacted_document,section)
                    st.session_state.prd_section_candidate={'document_id':item['document_id'],'version':version['version'],'section':section,'items':[entry.model_dump() for entry in result.items],'usage':usage}
                    st.session_state.prd_confirm_candidate=False
                except DocumentProblem as error:
                    st.error(str(error))
            candidate=st.session_state.get('prd_section_candidate')
            if candidate and candidate['document_id']==item['document_id'] and candidate['version']==version['version'] and candidate['section']==section:
                for entry in candidate['items']:
                    st.text(entry['text'])
                approved=st.checkbox('Replace this section with the candidate in a new version',key='prd_confirm_candidate')
                if st.button('Apply Section Candidate',disabled=not approved,key='prd_apply_candidate'):
                    content=document.model_copy(deep=True)
                    setattr(content,section,[Statement.model_validate(entry) for entry in candidate['items']])
                    save_document(store,inputs,content,item['document_id'],True,status,candidate['usage'])
                    st.session_state.pop('prd_section_candidate',None)
                    st.session_state.prd_editor_needs_reset=True
                    st.rerun()
    downloads(item,'prd_editor_export')
    usage_panel(version.get('usage'))
    store['editor_controls']={key:st.session_state[key] for key in st.session_state if key.startswith('prd_edit_')}


def library(store,dataset):
    st.subheader('PRD Library')
    st.caption('Documents and history are stored only in this session. Download structured JSON to restore editing later with the original source dataset.')
    rows=[]
    for identifier,item in store['documents'].items():
        version=latest(item)
        document=PRD.model_validate(version['content'])
        rows.append({'Document ID':identifier,'Document title':document.title,'Opportunity ID':version['inputs']['opportunity_id'] or 'Manual / saved evidence',
                     'Created':item['created_at'],'Last modified':version['saved_at'],'Version':version['version'],
                     'Status':version['status'],'Completeness %':completeness(document)['percentage']})
    if rows:
        st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch')
        options=list(store['documents'])
        if st.session_state.get('prd_library_choice') not in options:
            st.session_state.prd_library_choice=options[0]
            st.session_state.prd_library_delete_confirm=False
        selected=st.selectbox('Library document',options,key='prd_library_choice',format_func=lambda key:latest(store['documents'][key])['content']['title'],on_change=reset_library_confirmation)
        if selected is None:
            st.info('Choose a library document to open or export it.')
            return
        st.button('Open / Edit',key='prd_library_open',on_click=open_document,args=(store,selected))
        st.button('Duplicate',key='prd_library_duplicate',on_click=duplicate_current,args=(store,selected))
        downloads(store['documents'][selected],'prd_library_export')
        with st.expander('Delete document and its history'):
            st.checkbox('Confirm deletion of this draft and its history',key='prd_library_delete_confirm')
            st.button('Delete Document',key='prd_library_delete',disabled=not st.session_state.get('prd_library_delete_confirm'),on_click=delete_current,args=(store,selected))
    else:
        st.info('No PRDs yet. Use Generate PRD to create a manual template or explicitly request an AI draft.')
    with st.expander('Import a structured draft'):
        upload=st.file_uploader('ProductIQ PRD JSON',type=['json'],max_upload_size=10,key='prd_import_file')
        confirm=st.checkbox('Replace a matching document ID after reviewing this file',key='prd_import_confirm')
        if st.button('Import PRD Draft',disabled=upload is None,key='prd_import'):
            try:
                import_draft(store,dataset.dataset_id,set(dataset.frame.internal_id),upload.getvalue(),confirm)
            except DocumentProblem as error:
                st.error(str(error))
            else:
                st.session_state.prd_editor_needs_reset=True
                st.success('Draft restored. Imported API usage is not presented as a measured result; review the content before use.')
                st.rerun()


def reset_library_confirmation():
    st.session_state.prd_library_delete_confirm=False
