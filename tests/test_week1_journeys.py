"""Portfolio journeys through real sample data and a synthetic custom CSV.
All tests explicitly forbid live OpenAI clients.
"""

from local_fixture_mode import setUpModule, tearDownModule
from pathlib import Path
from unittest.mock import patch
import unittest
from streamlit.testing.v1 import AppTest
from services.llm_service import AISettings
from services.dataset_manager import current_dataset
from services.opportunities import evidence_catalog
from services.evidence import evidence_store
from services.prd_documents import latest,to_docx
from services.prd_models import PRD,PRDInputs

APP=Path(__file__).resolve().parents[1]/'app.py'


class WeekOneJourneys(unittest.TestCase):
    def setUp(self):
        config=patch('components.prd_studio.settings',return_value=AISettings())
        no_api=patch('services.llm_service.OpenAI',side_effect=AssertionError('Paid API calls are forbidden in tests'))
        config.start(); no_api.start()
        self.addCleanup(config.stop); self.addCleanup(no_api.stop)

    def create_approved_opportunity(self,app,dataset):
        app.switch_page('pages/product_opportunities.py').run()
        catalog=evidence_catalog(dataset,evidence_store(app.session_state,dataset.dataset_id))
        intent=next(item for item in catalog if item['kind']=='record')
        method='Saved Evidence'
        app.radio(key='opp_discover_method').set_value(method).run()
        app.multiselect(key='opp_discover_selection').select(intent['evidence_id']).run()
        app.button(key='opp_from_evidence').click().run()
        app.text_input(key='opp_form_title').set_value('Improve status information')
        app.text_area(key='opp_form_problem').set_value('The selected records show questions that need product-specific investigation.')
        app.number_input(key='opp_form_impact').set_value(4)
        app.number_input(key='opp_form_confidence').set_value(3)
        app.number_input(key='opp_form_effort').set_value(2)
        app.checkbox(key='opp_form_use_scores').check()
        app.selectbox(key='opp_form_status').select('Approved for PRD')
        app.checkbox(key='opp_form_reviewed').check()
        next(button for button in app.button if button.label=='Save Opportunity').click().run()
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))
        self.assertEqual(app.metric[3].value,'1')
        app.button(key='opp_create_prd').click().run()
        self.assertEqual(app.title[0].value,'PRD Studio')
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))
        # Only one explicitly selected original example enters the draft context.
        options=app.multiselect(key='prd_selected_evidence').options
        self.assertTrue(options)
        # AppTest stores internal values separately from formatted option labels.
        context_ids=[example['record_id'] for example in intent['examples']]
        self.assertTrue(context_ids)
        app.multiselect(key='prd_selected_evidence').select(context_ids[0]).run()
        app.button(key='prd_manual_create').click().run()
        self.assertEqual(len(app.exception),0,str([item.message for item in app.exception]))
        store=app.session_state.productiq_prds[dataset.dataset_id]
        document=store['documents'][store['active_id']]
        self.assertEqual(len(latest(document)['inputs']['customer_evidence']),1)
        self.assertEqual(latest(document)['inputs']['opportunity_id'],next(iter(app.session_state.productiq_opportunities[dataset.dataset_id]['items'])))
        app.button(key='prd_local_review').click().run()
        self.assertEqual(len(document['reviews']),1)
        self.assertTrue(any(item.label=='Export Word' for item in app.get('download_button')))
        version=latest(document)
        self.assertTrue(to_docx(PRD.model_validate(version['content']),PRDInputs.model_validate(version['inputs'])).startswith(b'PK'))
        return document

    def test_sample_dashboard_complaints_queries_evidence_opportunity_prd_review_export(self):
        app=AppTest.from_file(str(APP),default_timeout=90).run()
        self.assertEqual(app.metric[0].value,'21,694')
        app.switch_page('pages/complaint_analytics.py').run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(len(app.tabs),3)
        # Company/date/response filtering is additionally checked by the full
        # Complaint Analytics regression suite; this journey selects a company.
        app.multiselect(key='ca_companies').select(app.multiselect(key='ca_companies').options[0]).run()
        self.assertEqual(len(app.exception),0)
        app.switch_page('pages/customer_explorer.py').run()
        from services.preprocessing import load_banking77_cleaned
        first=load_banking77_cleaned().query_id.iloc[0]
        app.selectbox(key='ce_detail').select(first).run()
        app.button(key='ce_detail_save_'+first).click().run()
        self.assertEqual(len(app.session_state.productiq_evidence['items']),1)
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_banking77').click().run()
        dataset,_=current_dataset({'active_source':'banking77'})
        self.create_approved_opportunity(app,dataset)
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_cfpb').click().run()
        app.switch_page('pages/prd_studio.py').run()
        self.assertIn('No PRDs yet',' '.join(item.value for item in app.info))
        self.assertEqual(len(app.exception),0)

    def test_custom_upload_map_validate_activate_repeat_and_remove(self):
        app=AppTest.from_file(str(APP),default_timeout=90).run().switch_page('pages/data_sources.py').run()
        content=b'review,date,company,topic\nWhere is my delivery?,2026-05-01,Synthetic Shop,Delivery\nNot delivered yet,2026-06-01,Synthetic Shop,Delivery\nRefund please,2026-07-01,Synthetic Shop,Refund'
        app.file_uploader(key='import_file').set_value(('synthetic_journey.csv',content,'text/csv')).run()
        next(button for button in app.button if button.label=='Continue to Map Columns').click().run()
        app.checkbox(key='import_accept_1').check().run()
        next(button for button in app.button if button.label=='Validate Data').click().run()
        self.assertTrue(app.session_state.import_validation.valid)
        next(button for button in app.button if button.label=='Continue to Activate').click().run()
        next(button for button in app.button if button.label=='Activate Dataset').click().run()
        dataset=app.session_state.uploaded_dataset
        app.switch_page('pages/dashboard.py').run()
        self.assertEqual(app.metric[0].value,'3')
        app.switch_page('pages/customer_explorer.py').run()
        first=dataset.frame.internal_id.iloc[0]
        app.multiselect(key='universal_selected').select(first).run()
        app.button(key='universal_save_selected').click().run()
        self.create_approved_opportunity(app,dataset)
        app.switch_page('pages/data_sources.py').run()
        app.checkbox(key='import_remove_confirm').check().run()
        next(button for button in app.button if button.label=='Remove Uploaded Dataset').click().run()
        self.assertNotIn(dataset.dataset_id,app.session_state.productiq_prds)
        self.assertNotIn(dataset.dataset_id,app.session_state.productiq_prd_export_cache)
        self.assertEqual(len(app.exception),0)


if __name__=='__main__': unittest.main()
