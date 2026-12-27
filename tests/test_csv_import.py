"""Synthetic import scenarios, source isolation, and adaptive UI regressions."""

from local_fixture_mode import setUpModule, tearDownModule
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from services.csv_ingestion import read_csv_upload, ImportProblem
from services.standard_schema import suggest_mapping
from services.data_validation import validate_data
from services.dataset_capabilities import detect_capabilities
from services.dataset_manager import activate_upload, remove_upload, switch_dataset, active_source, current_dataset
from services.evidence import evidence_store, save_evidence, update_note, evidence_csv
from services.safe_export import csv_download
from components.adaptive_workspace import evidence_adapter
from components.import_workspace import template

APP = Path(__file__).resolve().parents[1] / 'app.py'


def parsed(text):
    return read_csv_upload(text.encode('utf-8'), 'synthetic.csv').frame


def validation(text, mapping=None, options=None):
    raw = parsed(text)
    mapping = mapping or {col: suggestion['field'] for col, suggestion in suggest_mapping(raw).items() if suggestion['field']}
    return raw, validate_data(raw, mapping, 'synthetic-source', options)


class IngestionTests(unittest.TestCase):
    def test_bom_delimiters_quoted_punctuation_and_multiline(self):
        for separator in [',',';','\t']:
            original = pd.DataFrame({'customer_feedback':['Not working, please help.','Line one\nLine two; café\t✓'], 'category':['Issue','Question']})
            data = original.to_csv(index=False,sep=separator).encode('utf-8-sig')
            result = read_csv_upload(data,'synthetic.csv')
            self.assertEqual(result.delimiter,separator)
            self.assertEqual(result.encoding,'UTF-8 with BOM')
            self.assertEqual(result.frame.customer_feedback.tolist(),original.customer_feedback.tolist())
        result = read_csv_upload('review\ncafé\n'.encode('cp1252'),'legacy.csv',encoding='Windows-1252')
        self.assertEqual(result.frame.iloc[0,0],'café')

    def test_bad_files_are_actionable(self):
        cases = [b'',b'   ',b'a,a\n1,2',b'a, A \n1,2',b',review\n1,help',b'review',b'a,b\n1,2,3',b'review\n"not closed',b'1,2\n3,4',b'\x00']
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ImportProblem):
                read_csv_upload(value,'bad.csv')
        with self.assertRaises(ImportProblem):
            read_csv_upload(b'review\nhello','bad.xlsx')
        with self.assertRaises(ImportProblem):
            read_csv_upload(b'review\nhello','big.csv',limit_mb=.000001)
        with self.assertRaises(ImportProblem):
            read_csv_upload(b'review\n\xff','encoding.csv')

    def test_missing_tokens_not_silently_replaced(self):
        frame = parsed('review,category\nNA,NULL\n,\nnot working,Issue')
        self.assertEqual(frame.iloc[0].tolist(),['NA','NULL'])
        self.assertEqual(frame.iloc[1].tolist(),['',''])


class MappingValidationTests(unittest.TestCase):
    def test_aliases_fuzzy_ambiguity_and_manual_mapping(self):
        raw = pd.DataFrame({' Customer Review ':['help'],'Created At':['2026-01-01'],'Sub Issue':['details'],'Query Intent':['ask'],'label':['unknown'],'score':['5'],'type':['unspecified'],'review_tex':['not working']})
        suggestions = suggest_mapping(raw)
        self.assertEqual(suggestions[' Customer Review ']['field'],'customer_feedback')
        self.assertEqual(suggestions['Created At']['field'],'date')
        self.assertEqual(suggestions['Sub Issue']['field'],'subcategory')
        self.assertEqual(suggestions['Query Intent']['field'],'intent')
        for field in ['label','score','type']:
            self.assertIsNone(suggestions[field]['field'])
        self.assertEqual(suggestions['review_tex']['status'],'Suggested — Review Required')
        custom = pd.DataFrame({'Voices':['Do not remove this!'],'Segment':['Delivery']})
        result = validate_data(custom,{'Voices':'customer_feedback','Segment':'category'},'manual')
        self.assertTrue(result.valid)
        self.assertEqual(result.frame.customer_feedback.iloc[0],custom.Voices.iloc[0])
        conflict = validate_data(custom,{'Voices':'category','Segment':'category'},'manual')
        self.assertFalse(conflict.valid)

    def test_minimal_feedback_and_category_only(self):
        for text,expected in [('review\nDo not remove punctuation!','feedback'),('topic\nDelivery','category')]:
            raw,result = validation(text)
            self.assertTrue(result.valid)
            cap = detect_capabilities(result.frame,result.options)
            self.assertTrue(cap[expected]['available'])
            self.assertFalse(cap['date']['available'])
            self.assertEqual(len(result.frame),len(raw))
        raw,result = validation('id,label\n001,Something',{'id':'record_id'})
        self.assertFalse(result.valid)
        self.assertFalse(validate_data(parsed('review\n   '),{'review':'customer_feedback'},'empty').valid)

    def test_missing_duplicates_stable_ids_and_original_preservation(self):
        raw,result = validation('id,review,topic\n001,  I cannot transfer!  , Transfers \n001,  I cannot transfer!  , Transfers \n,,')
        before = raw.copy(deep=True)
        self.assertTrue(result.valid)
        self.assertEqual(len(result.frame),3)
        self.assertEqual(result.frame.is_duplicate_record.sum(),2)
        self.assertEqual(result.review.sum(),3)
        self.assertTrue(result.frame.internal_id.is_unique)
        self.assertEqual(result.frame.record_id.iloc[0],'001')
        self.assertEqual(result.frame.customer_feedback.iloc[0],'  I cannot transfer!  ')
        again = validate_data(raw,result.mapping,'synthetic-source',result.options)
        self.assertEqual(result.frame.internal_id.tolist(),again.frame.internal_id.tolist())
        pd.testing.assert_frame_equal(raw,before)
        self.assertEqual(result.fields['Missing values'].sum(),3)

    def test_dates_need_explicit_ambiguity_resolution_and_keep_invalid_rows(self):
        text = 'review,date\nhelp,03/04/2026\nplease help,bad\nhello,2026-04-05'
        raw,result = validation(text)
        self.assertFalse(result.valid)
        result = validate_data(raw,{'review':'customer_feedback','date':'date'},'dates',{'dayfirst':True})
        self.assertTrue(result.valid)
        self.assertEqual(result.frame.date.iloc[0],pd.Timestamp('2026-04-03',tz='UTC'))
        self.assertTrue(pd.isna(result.frame.date.iloc[1]))
        self.assertEqual(len(result.frame),3)
        self.assertTrue(result.review.iloc[1])
        self.assertEqual(str(result.frame.date.dtype),'datetime64[us, UTC]')

    def test_ratings_no_assumed_scale_and_response_confirmations(self):
        raw,result = validation('review,rating,status,timely_response,state,sentiment\nhello,8,Open,YES,CA,positive\nhelp,bad,Closed,maybe,Paris,negative\nthanks,100,Closed,no,NY,neutral')
        self.assertFalse(result.valid)
        opts = {'rating_confirmed':True,'rating_bounds':(0,10),'status_confirmed':True,'location_kind':'US state codes'}
        result = validate_data(raw,result.mapping,'rating',opts)
        self.assertTrue(result.valid)
        self.assertEqual(result.frame.rating.notna().sum(),1)
        cap = detect_capabilities(result.frame,result.options)
        self.assertTrue(cap['rating']['available'])
        self.assertTrue(cap['response']['available'])
        self.assertTrue(cap['map']['available'])
        self.assertTrue(cap['sentiment']['available'])
        self.assertFalse(cap['timely']['available'])
        self.assertTrue(result.review.iloc[1])
        raw,result = validation('rating\n100\n50',options={'rating_confirmed':True})
        self.assertTrue(result.valid)
        self.assertEqual(result.frame.rating.mean(),75)

    def test_capabilities_do_not_substitute_fields(self):
        raw,result = validation('subcategory\nDelivery')
        cap = detect_capabilities(result.frame,result.options)
        self.assertTrue(cap['subcategory']['available'])
        self.assertFalse(cap['intent']['available'])
        self.assertFalse(cap['feedback']['available'])
        raw,result = validation('review,date,company\nhello,2026-01-01,A\nhelp,2026-02-01,B')
        self.assertTrue(result.valid)
        cap = detect_capabilities(result.frame,result.options)
        self.assertTrue(cap['date']['available'])
        self.assertTrue(cap['company_comparison']['available'])
        result = validate_data(parsed('topic\nDelivery\nUnknown'), {'topic':'category'}, 'labels', {'expected_values':{'category':['Delivery']}})
        self.assertTrue(result.valid)
        self.assertEqual(result.review.tolist(),[False,True])
        self.assertEqual(result.frame.category.tolist(),['Delivery','Unknown'])

    def test_formula_downloads_escape_cells_but_not_stored_data(self):
        raw,result = validation('review,topic\n=HYPERLINK(""evil""),@SUM(A1)\n+cmd,Safe\n-1,Safe\n   =1,Safe')
        original = raw.copy(deep=True)
        safe = pd.read_csv(StringIO(csv_download(raw).decode('utf-8-sig')),keep_default_na=False)
        for index in range(4):
            self.assertTrue(safe.review.iloc[index].startswith("'"))
        self.assertTrue(safe.topic.iloc[0].startswith("'"))
        pd.testing.assert_frame_equal(raw,original)


class DatasetSessionTests(unittest.TestCase):
    def test_activation_switching_confirmation_and_isolation(self):
        one, other = {}, {}
        raw,result = validation('review,intent\nhello,greet')
        self.assertEqual(active_source(one),'cfpb')
        self.assertEqual(active_source(one,'explorer'),'banking77')
        activate_upload(one,raw,result,'My Research')
        self.assertNotIn('uploaded_dataset',other)
        self.assertEqual(one['active_source'],'upload')
        self.assertEqual(current_dataset(one)[0].name,'My Research')
        one['ce_search']='stale'
        one['universal_filter_rating']=[5]
        store = evidence_store(one,result.dataset_id)
        dataset = one['uploaded_dataset']
        adapter = evidence_adapter(dataset,dataset.frame)
        query = adapter.query_id.iloc[0]
        self.assertEqual(save_evidence(store,adapter,[query],dataset.name),1)
        update_note(store,query,'Remember this')
        switch_dataset(one,'banking77')
        self.assertNotIn('ce_search',one)
        self.assertNotIn('universal_filter_rating',one)
        self.assertEqual(len(evidence_store(one)['items']),0)
        switch_dataset(one,'upload')
        self.assertEqual(len(evidence_store(one)['items']),1)
        self.assertEqual(store['items'][query]['source_dataset'],'My Research')
        raw2,result2=validation('review\nnew content')
        with self.assertRaises(ValueError):
            activate_upload(one,raw2,result2,'Replacement')
        activate_upload(one,raw2,result2,'Replacement',confirmed_replace=True)
        self.assertNotIn(result.dataset_id,one['dataset_evidence'])
        self.assertFalse(remove_upload(one))
        self.assertTrue(remove_upload(one,confirmed=True))
        self.assertEqual(one['active_source'],'cfpb')
        self.assertNotIn('uploaded_dataset',one)
        self.assertEqual(len(evidence_store(one,'banking77')['items']),0)

    def test_invalid_activation_cannot_replace_active_source(self):
        raw,result=validation('id\n001',{'id':'record_id'})
        state={'active_source':'cfpb'}
        with self.assertRaises(ValueError):
            activate_upload(state,raw,result,'Bad')
        self.assertEqual(state['active_source'],'cfpb')

    def test_template_is_ten_synthetic_rows(self):
        frame=template()
        self.assertEqual(len(frame),10)
        self.assertTrue(frame.record_id.str.startswith('SYNTHETIC-').all())
        self.assertTrue(frame.company.str.startswith('Synthetic').all())


class ImportPageTests(unittest.TestCase):
    def app(self):
        return AppTest.from_file(str(APP),default_timeout=60).run()

    def activated(self,text,options=None):
        # Seed before the initial render. In the real UI activation runs in a
        # callback before Streamlit builds the next page's widgets.
        app=AppTest.from_file(str(APP),default_timeout=60)
        raw,result=validation(text,options=options)
        self.assertTrue(result.valid)
        activate_upload(app.session_state,raw,result,'Synthetic Research')
        app.session_state.source_choice='upload'
        return app.run(),result

    def test_sources_page_and_mapping_validation_activation_workflow(self):
        app=self.app().switch_page('pages/data_sources.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(len(app.get('file_uploader')),1)
        app.file_uploader[0].set_value(('synthetic.csv', b'review,rating\nNot working,8\nGreat,10', 'text/csv')).run()
        self.assertEqual(len(app.exception),0)
        app.text_input(key='import_name').set_value('My synthetic feedback').run()
        next(button for button in app.button if button.label=='Continue to Map Columns').click().run()
        self.assertEqual(len(app.exception),0)
        app.checkbox(key='import_accept_1').check().run()
        next(button for button in app.button if button.label=='Validate Data').click().run()
        self.assertEqual(len(app.exception),0)
        self.assertFalse(app.session_state.import_validation.valid)
        app.checkbox(key='import_rating_confirmed').check().run()
        self.assertTrue(app.session_state.import_validation.valid)
        next(button for button in app.button if button.label=='Continue to Activate').click().run()
        next(button for button in app.button if button.label=='Activate Dataset').click().run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.session_state.active_source,'upload')
        self.assertEqual(app.session_state.uploaded_dataset.name,'My synthetic feedback')
        self.assertIn('Dataset activated',app.success[0].value)
        app.switch_page('pages/dashboard.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,'2')
        self.assertIn('Average Rating',[metric.label for metric in app.metric])

    def test_minimal_category_and_feedback_adaptive_pages(self):
        for text in ['review\nPlease help\nNot working', 'topic\nDelivery\nRefunds']:
            app,result=self.activated(text)
            self.assertEqual(len(app.exception),0)
            self.assertIn('Total Records',[metric.label for metric in app.metric])
            self.assertLessEqual(len(app.metric),4)
            app.switch_page('pages/complaint_analytics.py').run()
            self.assertEqual(len(app.exception),0)
            app.switch_page('pages/customer_explorer.py').run()
            self.assertEqual(len(app.exception),0)
            self.assertEqual(len(app.tabs),3)
            if 'customer_feedback' not in result.frame:
                self.assertIn('Add a customer feedback column',' '.join(item.value for item in app.info))

    def test_custom_evidence_survives_source_switches_and_no_global_text_cache(self):
        app,result=self.activated('review,intent,company,date\nNot working,report,A,2026-01-01\nPlease help,ask,B,2026-02-01')
        with patch('components.explorer_workspace.language_patterns',side_effect=AssertionError('Uploaded text entered sample analysis')):
            app.switch_page('pages/customer_explorer.py').run()
            self.assertEqual(len(app.exception),0)
        query=result.frame.internal_id.iloc[0]
        app.multiselect(key='universal_selected').select(query).run()
        app.button(key='universal_save_selected').click().run()
        self.assertEqual(len(app.exception),0, str([item.message for item in app.exception]))
        self.assertEqual(len(evidence_store(app.session_state,result.dataset_id)['items']),1)
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_banking77').click().run()
        app.switch_page('pages/customer_explorer.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,'10,003')
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_upload').click().run()
        app.switch_page('pages/customer_explorer.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(len(evidence_store(app.session_state)['items']),1)
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_cfpb').click().run()
        app.switch_page('pages/dashboard.py').run()
        self.assertEqual(app.metric[0].value,'21,694')
        self.assertEqual(len(app.exception),0)

    def test_sidebar_selector_changes_only_after_explicit_choice(self):
        # Isolate the sidebar because the installed AppTest runner uses legacy
        # multipage execution after switch_page(), skipping the entrypoint UI.
        app = AppTest.from_string('''
import streamlit as st
from components.dataset_controls import dataset_selector
dataset_selector()
st.write(st.session_state.get('active_source', 'page defaults'))
''').run()
        self.assertIsNone(app.sidebar.selectbox(key='source_choice').value)
        app.sidebar.selectbox(key='source_choice').select('banking77').run()
        self.assertEqual(app.session_state.active_source,'banking77')
        app.sidebar.selectbox(key='source_choice').select('upload').run()
        self.assertEqual(app.session_state.active_source,'banking77')
        self.assertIn('Upload and activate',app.sidebar.info[0].value)
        app.sidebar.selectbox(key='source_choice').select('cfpb').run()
        self.assertEqual(app.session_state.active_source,'cfpb')
        app.sidebar.selectbox(key='source_choice').set_value(None).run()
        self.assertEqual(app.session_state.active_source,'cfpb')

    def test_rich_upload_filters_comparisons_maps_and_evidence_notes(self):
        frame = pd.DataFrame({
            'review':['Not delivered','Good service','Refund pending','Not working','Delivered','Please help'],
            'date':['2026-01-10','2026-02-10','2026-03-10','2026-04-10','2026-05-10','2026-06-10'],
            'company':['A','B']*3, 'topic':['Delivery','Payments']*3,
            'subcategory':['Tracking','Refund']*3, 'intent':['track','refund']*3,
            'rating':[10,20,30,40,50,60], 'status':['Open','Closed']*3,
            'state':['CA','NY','DC','Paris','CA','NY'], 'sentiment':['negative','positive']*3,
            'timely_response':['yes','no']*3,
        })
        app,result = self.activated(frame.to_csv(index=False), options={'rating_confirmed':True,'rating_bounds':(0,100),'status_confirmed':True,'location_kind':'US state codes'})
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))
        self.assertGreaterEqual(len(app.get('plotly_chart')),7)
        app.multiselect(key='universal_filter_company').select('A').run()
        self.assertEqual(app.metric[0].value,'3')
        self.assertEqual(len(app.exception),0)
        next(button for button in app.button if button.label=='Reset filters').click().run()
        self.assertEqual(app.metric[0].value,'6')
        app.switch_page('pages/customer_explorer.py').run()
        self.assertEqual(len(app.exception),0)
        query=result.frame.internal_id.iloc[0]
        app.multiselect(key='universal_selected').select(query).run()
        app.button(key='universal_save_selected').click().run()
        key='universal_note_'+query
        app.text_area(key=key).set_value('=unsafe spreadsheet formula').run()
        store=evidence_store(app.session_state,result.dataset_id)
        self.assertEqual(store['items'][query]['research_note'],'=unsafe spreadsheet formula')
        exported=pd.read_csv(StringIO(evidence_csv(store).decode('utf-8-sig')))
        self.assertTrue(exported.research_note.iloc[0].startswith("'="))
        app.checkbox(key='universal_confirm_clear').check().run()
        next(button for button in app.button if button.label=='Clear All Saved Evidence').click().run()
        self.assertFalse(evidence_store(app.session_state,result.dataset_id)['items'])
        self.assertEqual(len(app.exception),0)


if __name__=='__main__':
    unittest.main()
