"""Portable public-demo tests: no private fixture CSVs, keys, or paid requests."""
from io import BytesIO
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch
from zipfile import ZipFile
from streamlit.testing.v1 import AppTest
from services.runtime_config import data_mode,paid_ai_enabled,source_labels
from services.data_loading import load_dataset,DATASETS,DatasetSpec
from services.dataset_manager import sample_dataset
from services.demo_data import build_demo_files
from services.llm_service import settings,AISettings,prepare_request,execute_request
from services.prd_models import PRDInputs,PRD
from services.prd_documents import DocumentProblem,manual_template,latest,to_docx,to_markdown

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app.py'


class PublicDeploymentTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'PRODUCTIQ_DATA_MODE':'demo','PRODUCTIQ_ENABLE_PAID_AI':'false','OPENAI_API_KEY':''})
        dotenv=patch('services.llm_service.load_dotenv')
        config=patch('components.prd_studio.settings',return_value=AISettings())
        no_network=patch('services.llm_service.OpenAI',side_effect=AssertionError('Paid/network client forbidden in public demo tests'))
        for fixture in (env,dotenv,config,no_network):
            fixture.start(); self.addCleanup(fixture.stop)

    def app(self):
        return AppTest.from_file(str(APP),default_timeout=60).run()

    def test_demo_is_default_and_paid_ai_needs_explicit_owner_flag(self):
        with patch.dict(os.environ,{},clear=True),patch('services.runtime_config.load_dotenv'):
            self.assertEqual(data_mode({}),'demo')
            self.assertFalse(paid_ai_enabled({}))
            self.assertFalse(paid_ai_enabled({'PRODUCTIQ_ENABLE_PAID_AI':'1'}))
            self.assertTrue(paid_ai_enabled({'PRODUCTIQ_ENABLE_PAID_AI':True}))
            self.assertEqual(data_mode({'PRODUCTIQ_DATA_MODE':'invalid'}),'demo')
        self.assertFalse(settings({'OPENAI_API_KEY':'fake-key'}).allow_paid_api)
        with patch.dict(os.environ,{},clear=True),patch('services.runtime_config.load_dotenv'):
            configured=settings({'OPENAI_API_KEY':'fake-key','PRODUCTIQ_ENABLE_PAID_AI':True,'OPENAI_MODEL':'configured-model'})
        self.assertTrue(configured.allow_paid_api)
        self.assertEqual(configured.model,'configured-model')

    def test_service_guard_blocks_paid_call_even_with_key_and_consent(self):
        inputs=PRDInputs(dataset_id='demo_cfpb',dataset_name='Synthetic',opportunity_id=None,product_name='Demo',feature_name='Status detail',
            problem_statement='People need clearer status information.',target_users='',business_objective='',constraints='',additional_context='',success_metrics='',customer_evidence=[])
        config=AISettings(api_key='fake-key',allow_paid_api=False)
        request=prepare_request(config,inputs)
        client=MagicMock()
        with self.assertRaises(DocumentProblem):
            execute_request(config,request,inputs,request.fingerprint,client=client)
        client.responses.parse.assert_not_called()

    def test_demo_loader_never_uses_private_paths_and_types_are_preserved(self):
        private=DatasetSpec('Unavailable private source',Path('/unavailable/private/customer.csv'),'Private','Not public')
        with patch.dict(DATASETS,{'cfpb':private,'banking77':private}):
            complaints=load_dataset('cfpb'); queries=load_dataset('banking77')
        self.assertTrue(complaints.spec.is_synthetic)
        self.assertEqual((complaints.status,len(complaints.frame)),('Available',96))
        self.assertEqual((queries.status,len(queries.frame)),('Available',24))
        self.assertEqual(queries.frame.category.nunique(),6)
        self.assertTrue(complaints.frame.complaint_id.str.startswith('SYN-C-').all())
        self.assertTrue(complaints.frame.complaint_id.is_unique)
        self.assertEqual(set(complaints.frame.zip_code),{'00000'})
        self.assertIn('UTC',str(complaints.frame.date_received.dtype))
        self.assertTrue(queries.frame.query_id.is_unique)
        self.assertFalse(queries.frame.business_category_needs_review.any())
        self.assertEqual(sample_dataset('cfpb')[0].dataset_id,'demo_cfpb')
        self.assertEqual(sample_dataset('banking77')[0].dataset_id,'demo_banking77')

    def test_bundled_synthetic_files_match_the_no_private_data_generator(self):
        manifest=json.loads((ROOT/'demo_data/manifest.json').read_text())
        with tempfile.TemporaryDirectory() as temporary:
            generated=build_demo_files(temporary)
            self.assertEqual(generated,manifest)
            for name in manifest['datasets']:
                self.assertEqual((Path(temporary)/name).read_bytes(),(ROOT/'demo_data'/name).read_bytes())

    def test_all_six_routes_render_without_credentials_or_private_data(self):
        from utils.navigation import SCREENS
        app=self.app()
        self.assertEqual(app.metric[0].value,'96')
        for title,screen in SCREENS.items():
            app.switch_page(screen.path).run()
            self.assertEqual(len(app.exception),0,f'{title}: {[error.message for error in app.exception]}')
            self.assertEqual(app.title[0].value,title)
        app.switch_page('pages/customer_explorer.py').run()
        self.assertEqual(app.metric[0].value,'24')
        self.assertTrue(any('Synthetic Query Demo' in value.value for value in app.markdown))

    def test_public_manual_prd_review_and_exports_need_no_key(self):
        self.assertFalse(settings({}).api_key)
        app=self.app().switch_page('pages/prd_studio.py').run()
        app.text_input(key='prd_input_feature_name').set_value('Clearer demo status')
        app.text_area(key='prd_input_problem_statement').set_value('Fictional users need a clearer status explanation.').run()
        app.button(key='prd_manual_create').click().run()
        self.assertEqual(len(app.exception),0,str([error.message for error in app.exception]))
        store=app.session_state.productiq_prds['demo_cfpb']
        item=store['documents'][store['active_id']]
        app.button(key='prd_local_review').click().run()
        self.assertTrue(item['reviews'])
        version=latest(item); context=PRDInputs.model_validate(version['inputs']); document=PRD.model_validate(version['content'])
        self.assertIn('## Problem Statement',to_markdown(document,context))
        with ZipFile(BytesIO(to_docx(document,context))) as archive:
            self.assertIn('word/document.xml',archive.namelist())
        app.radio(key='prd_creation_mode').set_value('OpenAI generation').run()
        self.assertFalse(any(button.key=='prd_ai_generate' for button in app.button))
        self.assertIn('Paid AI calls are disabled',' '.join(value.value for value in app.info))

    def test_demo_saved_evidence_to_opportunity_to_prd_keeps_demo_provenance(self):
        from services.preprocessing import load_banking77_cleaned
        from services.evidence import evidence_store
        from services.opportunities import evidence_catalog
        app=self.app().switch_page('pages/customer_explorer.py').run()
        queries=load_dataset('banking77').frame
        query=queries.query_id.iloc[0]
        app.selectbox(key='ce_detail').select(query).run()
        app.button(key='ce_detail_save_'+query).click().run()
        store=evidence_store(app.session_state,'demo_banking77')
        self.assertEqual(len(store['items']),1)
        self.assertEqual(next(iter(store['items'].values()))['source_dataset'],'Synthetic Query Demo')
        app.switch_page('pages/data_sources.py').run()
        app.button(key='import_use_banking77').click().run()
        app.switch_page('pages/product_opportunities.py').run()
        dataset=sample_dataset('banking77')[0]
        item=next(entry for entry in evidence_catalog(dataset,store) if entry['kind']=='record')
        app.radio(key='opp_discover_method').set_value('Saved Evidence').run()
        app.multiselect(key='opp_discover_selection').select(item['evidence_id']).run()
        app.button(key='opp_from_evidence').click().run()
        app.text_input(key='opp_form_title').set_value('Improve fictional delivery information')
        app.text_area(key='opp_form_problem').set_value('The selected fictional example asks about delivery status.')
        app.selectbox(key='opp_form_status').select('Approved for PRD')
        app.checkbox(key='opp_form_reviewed').check()
        next(button for button in app.button if button.label=='Save Opportunity').click().run()
        app.button(key='opp_create_prd').click().run()
        app.multiselect(key='prd_selected_evidence').select(item['record_ids'][0]).run()
        app.button(key='prd_manual_create').click().run()
        self.assertEqual(len(app.exception),0,str([error.message for error in app.exception]))
        self.assertIn('demo_banking77',app.session_state.productiq_prds)
        self.assertNotIn('banking77',app.session_state.productiq_prds)

    def test_custom_upload_remains_session_only_in_public_mode(self):
        app=self.app().switch_page('pages/data_sources.py').run()
        app.file_uploader(key='import_file').set_value(('fictional.csv',b'review,topic\nSynthetic delivery question,Delivery\nSynthetic refund question,Refund','text/csv')).run()
        next(button for button in app.button if button.label=='Continue to Map Columns').click().run()
        next(button for button in app.button if button.label=='Validate Data').click().run()
        self.assertTrue(app.session_state.import_validation.valid)
        next(button for button in app.button if button.label=='Continue to Activate').click().run()
        next(button for button in app.button if button.label=='Activate Dataset').click().run()
        app.switch_page('pages/dashboard.py').run()
        self.assertEqual(app.metric[0].value,'2')
        self.assertEqual(len(app.exception),0)
        self.assertNotIn('uploaded_dataset',self.app().session_state)

    def test_public_copy_excludes_private_material_and_absolute_runtime_paths(self):
        spec=importlib.util.spec_from_file_location('publication',ROOT/'scripts/prepare_public_copy.py')
        module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        names={str(path.relative_to(ROOT)) for path in module.publication_files()}
        self.assertIn('app.py',names)
        self.assertIn('uv.lock',names)
        self.assertIn('utils/styles.css',names)
        self.assertIn('demo_data/complaints_cleaned.csv',names)
        self.assertNotIn('docs/eda_report.md',names)
        self.assertNotIn('docs/eda_banking77_report.md',names)
        self.assertFalse(any(name.startswith('data/') and name.endswith('.csv') for name in names))
        self.assertNotIn('.env',names); self.assertNotIn('.streamlit/secrets.toml',names)
        for folder in ('services','components','pages','utils'):
            for path in (ROOT/folder).glob('*.py'):
                self.assertNotIn('/Users/',path.read_text(),str(path))
        from utils.navigation import NAVIGATION
        for screen in NAVIGATION:
            directory=ROOT
            for part in Path(screen.path).parts:
                self.assertIn(part,{entry.name for entry in directory.iterdir()})
                directory=directory/part
        with tempfile.TemporaryDirectory() as parent:
            target=Path(parent)/'public'
            copied=module.prepare_copy(target)
            self.assertTrue(copied)
            self.assertFalse((target/'data/raw/customer_complaints.csv').exists())
            self.assertFalse((target/'.env').exists())
            with self.assertRaises(ValueError): module.prepare_copy(target)


if __name__=='__main__': unittest.main()
