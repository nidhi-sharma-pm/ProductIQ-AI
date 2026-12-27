"""Synthetic and real-source opportunity workflows, provenance, and PRD handoff."""

from local_fixture_mode import setUpModule, tearDownModule
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import unittest
import pandas as pd
from streamlit.testing.v1 import AppTest
from services.csv_ingestion import read_csv_upload
from services.data_validation import validate_data
from services.dataset_manager import Dataset,activate_upload,sample_dataset,switch_dataset,remove_upload
from services.evidence import evidence_store,save_evidence
from components.adaptive_workspace import evidence_adapter
from components.opportunity_charts import prioritization_matrix
from services.opportunities import (opportunity_store,priority_score,evidence_catalog,evidence_count,record_evidence,
    save_opportunity,delete_opportunity,backlog_table,summary,export_json,export_csv,import_json,create_prd_handoff)

APP = Path(__file__).resolve().parents[1]/'app.py'


def custom_dataset():
    raw = read_csv_upload(b'review,topic,intent\nNot delivered,Delivery,track\nWhere is my parcel?,Delivery,track\nRefund please,Payments,refund','synthetic.csv').frame
    result = validate_data(raw,{'review':'customer_feedback','topic':'category','intent':'intent'},'opportunities-synthetic')
    return Dataset(result.dataset_id,'Synthetic Research','Synthetic CSV',raw,result.frame,result.mapping,result.options,result)


def values(**updates):
    return dict({'title':'Improve delivery visibility','customer_problem':'Two supplied examples ask about delivery. The cause needs validation.',
                 'category':'Delivery','impact':4,'confidence':3,'effort':2,'status':'Under Review','owner':'PM'},**updates)


class OpportunityServicesTests(unittest.TestCase):
    def setUp(self):
        self.dataset=custom_dataset()
        self.state={}
        self.store=opportunity_store(self.state,self.dataset.dataset_id)
        self.catalog=evidence_catalog(self.dataset,{'items':{}})
        self.group=next(item for item in self.catalog if item['field']=='category' and item['label']=='Delivery')

    def test_priority_range_unscored_and_input_validation(self):
        self.assertEqual(priority_score(4,3,2),6)
        self.assertEqual(priority_score(5,5,1),25)
        self.assertEqual(priority_score(1,1,5),.2)
        self.assertIsNone(priority_score(None,None,None))
        for scores in [(0,3,2),(4,6,2),(4,3,0),(True,2,3),(2.5,2,3),(None,2,3)]:
            with self.subTest(scores=scores),self.assertRaises(ValueError):
                priority_score(*scores)

    def test_create_update_delete_confirmation_and_dynamic_kpis(self):
        item=save_opportunity(self.store,self.dataset,values(),[self.group])
        identifier=item['opportunity_id']
        self.assertEqual(item['priority_score'],6)
        self.assertEqual(item['evidence_count'],2)
        self.assertEqual(summary(self.store),{'total':1,'review':1,'high':0,'approved':0})
        before=item['created_at']
        edited=save_opportunity(self.store,self.dataset,values(title='Changed',impact=5,confidence=5),[self.group],identifier)
        self.assertEqual(edited['revision'],2)
        self.assertEqual(edited['created_at'],before)
        self.assertEqual(edited['priority_score'],12.5)
        self.assertEqual(summary(self.store)['high'],1)
        self.assertFalse(delete_opportunity(self.store,identifier))
        self.assertTrue(delete_opportunity(self.store,identifier,confirmed=True))
        self.assertEqual(summary(self.store)['total'],0)
        with self.assertRaises(ValueError):
            save_opportunity(self.store,self.dataset,values(title=' '),[])
        with self.assertRaises(ValueError):
            save_opportunity(self.store,self.dataset,values(status='Unknown'),[])

    def test_saved_evidence_linkage_and_overlapping_groups_count_once(self):
        saved=evidence_store(self.state,self.dataset.dataset_id)
        adapter=evidence_adapter(self.dataset,self.dataset.frame)
        save_evidence(saved,adapter,[adapter.query_id.iloc[0]],self.dataset.name)
        catalog=evidence_catalog(self.dataset,saved)
        record=next(item for item in catalog if item['kind']=='record')
        intent=next(item for item in catalog if item['field']=='intent' and item['label']=='track')
        self.assertEqual(evidence_count([self.group,intent,record]),2)
        item=save_opportunity(self.store,self.dataset,values(),[self.group,intent,record])
        saved['items'].clear()
        self.assertEqual(item['evidence_count'],2)
        self.assertEqual(len(item['evidence']),3)
        self.assertEqual(item['evidence'][0]['examples'][0]['customer_feedback'],'Not delivered')

    def test_approval_requires_evidence_and_review_and_handoff_is_snapshot(self):
        for evidence,reviewed in [([],True),([self.group],False)]:
            with self.assertRaises(ValueError):
                save_opportunity(self.store,self.dataset,values(status='Approved for PRD'),evidence,reviewed=reviewed)
        item=save_opportunity(self.store,self.dataset,values(status='Approved for PRD'),[self.group],reviewed=True)
        payload=create_prd_handoff(self.state,self.store,item['opportunity_id'])
        self.assertEqual(payload['opportunity_id'],item['opportunity_id'])
        self.assertEqual(payload['dataset_id'],self.dataset.dataset_id)
        self.assertEqual(payload['evidence'],item['evidence'])
        payload['opportunity']['title']='Different snapshot'
        self.assertNotEqual(payload['opportunity']['title'],item['title'])
        item['evidence'][0]['label']='tampered'
        with self.assertRaises(ValueError):
            create_prd_handoff(self.state,self.store,item['opportunity_id'])

    def test_literal_search_filters_sort_unscored_and_matrix(self):
        save_opportunity(self.store,self.dataset,values(title='Delivery [track]',impact=5,confidence=5,effort=1),[self.group])
        save_opportunity(self.store,self.dataset,values(title='Refund',category='Payments',status='Deferred',impact=None,confidence=None,effort=None),[])
        self.assertEqual(len(backlog_table(self.store,search='[TRACK]')),1)
        self.assertEqual(len(backlog_table(self.store,statuses=['Deferred'])),1)
        self.assertEqual(len(backlog_table(self.store,categories=['Delivery'])),1)
        table=backlog_table(self.store)
        self.assertEqual(table.title.iloc[0],'Delivery [track]')
        self.assertTrue(pd.isna(table.priority_score.iloc[-1]))
        chart=prioritization_matrix(list(self.store['items'].values()))
        self.assertEqual(len(chart.data),1)
        self.assertEqual(chart.data[0].x[0],1)
        self.assertGreaterEqual(chart.data[0].marker.size[0],12)
        self.assertEqual(len(chart.layout.annotations),4)

    def test_export_import_roundtrip_conflicts_atomicity_and_formula_safety(self):
        item=save_opportunity(self.store,self.dataset,values(title='=HYPERLINK("unsafe")',status='Approved for PRD'),[self.group],reviewed=True)
        output=export_json(self.store,self.dataset)
        restored=opportunity_store({},self.dataset.dataset_id)
        self.assertEqual(import_json(restored,self.dataset,output),1)
        restored_item=restored['items'][item['opportunity_id']]
        self.assertEqual(restored_item['title'],item['title'])
        self.assertEqual(restored_item['evidence'],item['evidence'])
        self.assertEqual(restored_item['status'],'Approved for PRD')
        with self.assertRaises(ValueError):
            import_json(restored,self.dataset,output)
        self.assertEqual(import_json(restored,self.dataset,output,replace_existing=True),1)
        csv=pd.read_csv(StringIO(export_csv(self.store).decode('utf-8-sig')))
        self.assertTrue(csv.title.iloc[0].startswith("'="))
        self.assertTrue(item['title'].startswith('='))
        broken=json.loads(output)
        broken['opportunities'][0]['effort']=0
        previous=deepcopy(restored)
        with self.assertRaises(ValueError):
            import_json(restored,self.dataset,json.dumps(broken).encode(),True)
        self.assertEqual(restored,previous)

    def test_import_rejects_foreign_and_fabricated_evidence(self):
        item=save_opportunity(self.store,self.dataset,values(),[self.group])
        output=json.loads(export_json(self.store,self.dataset))
        for mutate in ['dataset','record_ids','examples','record_count','duplicate_ids','malformed']:
            changed=deepcopy(output)
            row=changed['opportunities'][0]
            if mutate=='dataset': changed['dataset']['dataset_id']='other'
            elif mutate=='record_ids': row['evidence'][0]['record_ids']=['foreign']
            elif mutate=='examples': row['evidence'][0]['examples'][0]['customer_feedback']='invented demand'
            elif mutate=='record_count': row['evidence'][0]['record_count']=500000
            elif mutate=='duplicate_ids': changed['opportunities'].append(deepcopy(row))
            else: row['evidence'][0]['examples']=['malformed']
            with self.subTest(case=mutate),self.assertRaises(ValueError):
                import_json({'items':{}},self.dataset,json.dumps(changed).encode())
        for data in [b'not json',b'[]',b'{"schema_version":999}',b'{"number": NaN}']:
            with self.assertRaises(ValueError):
                import_json(self.store,self.dataset,data)

    def test_dataset_isolation_switching_and_removal_cleans_handoffs(self):
        item=save_opportunity(self.store,self.dataset,values(status='Approved for PRD'),[self.group],reviewed=True)
        create_prd_handoff(self.state,self.store,item['opportunity_id'])
        self.assertFalse(opportunity_store({},self.dataset.dataset_id)['items'])
        self.assertFalse(opportunity_store(self.state,'banking77')['items'])
        self.state['uploaded_dataset']=self.dataset
        self.state['active_source']='upload'
        self.state['opp_backlog_search']='old filter'
        switch_dataset(self.state,'banking77')
        self.assertNotIn('opp_backlog_search',self.state)
        self.assertEqual(len(self.store['items']),1)
        switch_dataset(self.state,'upload')
        remove_upload(self.state,confirmed=True)
        self.assertNotIn(self.dataset.dataset_id,self.state['productiq_opportunities'])
        self.assertNotIn(self.dataset.dataset_id,self.state['productiq_prd_handoffs'])

    def test_real_sample_semantics_and_stable_saved_banking_ids(self):
        cfpb,_=sample_dataset('cfpb')
        catalog=evidence_catalog(cfpb,{'items':{}})
        self.assertTrue(catalog)
        self.assertEqual(sum(item['record_count'] for item in catalog if item['field']=='category'),21694)
        self.assertFalse(any('customer_feedback' in example for item in catalog for example in item['examples']))
        banking,_=sample_dataset('banking77')
        saved={'items':{'one':{'query_id':banking.raw.query_id.iloc[0],'research_note':'PM note'}}}
        catalog=evidence_catalog(banking,saved)
        self.assertEqual(sum(item['record_count'] for item in catalog if item['field']=='intent'),10003)
        record=next(item for item in catalog if item['kind']=='record')
        self.assertTrue(record['record_ids'][0].startswith('banking77:'))
        self.assertEqual(record['examples'][0]['customer_feedback'],banking.raw.text.iloc[0])


class OpportunityPageTests(unittest.TestCase):
    def app(self):
        app=AppTest.from_file(str(APP),default_timeout=60)
        dataset=custom_dataset()
        app.session_state.uploaded_dataset=dataset
        app.session_state.active_source='upload'
        app.session_state.source_choice='upload'
        return app.run().switch_page('pages/product_opportunities.py').run(),dataset

    def save_form(self,app,title='Better delivery',scored=True,approved=False):
        app.text_input(key='opp_form_title').set_value(title)
        app.text_area(key='opp_form_problem').set_value('The supplied examples ask about delivery; further research is needed.')
        if scored:
            app.number_input(key='opp_form_impact').set_value(4)
            app.number_input(key='opp_form_confidence').set_value(3)
            app.number_input(key='opp_form_effort').set_value(2)
            app.checkbox(key='opp_form_use_scores').check()
        if approved:
            app.selectbox(key='opp_form_status').select('Approved for PRD')
            app.checkbox(key='opp_form_reviewed').check()
        next(button for button in app.button if button.label=='Save Opportunity').click().run()
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))

    def test_empty_create_manual_edit_search_delete(self):
        app,dataset=self.app()
        self.assertEqual(len(app.exception),0)
        self.assertEqual([metric.value for metric in app.metric],['0','0','0','0'])
        self.assertEqual([tab.label for tab in app.tabs],['Discover Opportunities','Opportunity Backlog','Prioritization Matrix'])
        app.button(key='opp_create').click().run()
        self.save_form(app)
        self.assertEqual(app.metric[0].value,'1')
        store=app.session_state.productiq_opportunities[dataset.dataset_id]
        item=next(iter(store['items'].values()))
        self.assertEqual(item['priority_score'],6)
        self.assertEqual(item['evidence_count'],0)
        app.button(key='opp_edit').click().run()
        self.save_form(app,title='Edited delivery')
        self.assertEqual(store['items'][item['opportunity_id']]['revision'],2)
        app.text_input(key='opp_backlog_search').set_value('no-match').run()
        self.assertIn('No opportunities match',' '.join(item.value for item in app.info))
        app.text_input(key='opp_backlog_search').set_value('EDITED').run()
        app.checkbox(key='opp_confirm_delete').check().run()
        app.button(key='opp_delete').click().run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,'0')

    def test_group_evidence_approval_and_create_prd_navigation(self):
        app,dataset=self.app()
        app.radio(key='opp_discover_method').set_value('Categories and Issues').run()
        category=next(item for item in evidence_catalog(dataset,{'items':{}}) if item['field']=='category' and item['label']=='Delivery')
        app.multiselect(key='opp_discover_selection').select(category['evidence_id']).run()
        app.button(key='opp_from_evidence').click().run()
        self.save_form(app,approved=True)
        store=app.session_state.productiq_opportunities[dataset.dataset_id]
        item=next(iter(store['items'].values()))
        self.assertEqual(item['evidence_count'],2)
        self.assertEqual(app.metric[3].value,'1')
        app.button(key='opp_create_prd').click().run()
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))
        self.assertEqual(app.title[0].value,'PRD Studio')
        self.assertEqual([tab.label for tab in app.tabs],['Generate PRD','AI Product Challenger','PRD Library'])
        payload=app.session_state.productiq_prd_handoffs[dataset.dataset_id]
        self.assertEqual(payload['opportunity_id'],item['opportunity_id'])
        self.assertEqual(len(payload['evidence']),1)
        self.assertTrue(any(button.label=='Download PRD Input Bundle' for button in app.get('download_button')))

    def test_export_restore_and_validation_errors(self):
        app,dataset=self.app()
        app.button(key='opp_create').click().run()
        self.save_form(app,scored=False)
        store=app.session_state.productiq_opportunities[dataset.dataset_id]
        self.assertIsNone(next(iter(store['items'].values()))['priority_score'])
        data=export_json(store,dataset)
        app.button(key='opp_export').click().run()
        self.assertTrue(any(button.label=='Download Opportunities JSON' for button in app.get('download_button')))
        app.file_uploader(key='opp_import_file').set_value(('opportunities.json',data,'application/json')).run()
        app.button(key='opp_import_button').click().run()
        self.assertTrue(app.error)
        self.assertEqual(len(store['items']),1)
        app.checkbox(key='opp_import_replace').check().run()
        app.button(key='opp_import_button').click().run()
        self.assertEqual(len(app.exception),0)
        self.assertIn('restored',' '.join(item.value for item in app.success))
        app.button(key='opp_create').click().run()
        app.selectbox(key='opp_form_status').select('Approved for PRD')
        self.save_form(app,title='Cannot approve without evidence')
        self.assertIn('Review the supporting evidence',' '.join(item.value for item in app.error))
        self.assertEqual(len(store['items']),1)

    def test_switch_datasets_preserves_backlogs_and_hides_foreign_prd(self):
        app,dataset=self.app()
        app.button(key='opp_create').click().run()
        self.save_form(app)
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_banking77').click().run()
        app.switch_page('pages/product_opportunities.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,'0')
        self.assertIn('training dataset distributions',' '.join(item.value for item in app.caption))
        app.switch_page('pages/prd_studio.py').run()
        self.assertIn('No PRDs yet',' '.join(item.value for item in app.info))
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_upload').click().run()
        app.switch_page('pages/product_opportunities.py').run()
        self.assertEqual(app.metric[0].value,'1')
        self.assertEqual(len(app.exception),0)


if __name__=='__main__':
    unittest.main()
