"""Owner-controlled, fail-safe deployment settings. No visitor can enable paid AI."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]


def owner_value(name,default=None,secrets=None):
    load_dotenv(ROOT/'.env',override=False)
    if os.environ.get(name) not in (None,''):
        return os.environ[name]
    if secrets is None:
        import streamlit as st
        secrets=st.secrets
    try:
        value=secrets.get(name,default)
        return default if value in (None,'') else value
    except Exception:
        return default


def data_mode(secrets=None):
    value=owner_value('PRODUCTIQ_DATA_MODE','demo',secrets)
    return 'local' if isinstance(value,str) and value.strip().lower()=='local' else 'demo'


def paid_ai_enabled(secrets=None):
    value=owner_value('PRODUCTIQ_ENABLE_PAID_AI',False,secrets)
    return value is True or (isinstance(value,str) and value.strip().lower()=='true')


def sample_namespace(source):
    return 'demo_'+source if data_mode()=='demo' else source


def source_labels():
    if data_mode()=='demo':
        return {'cfpb':'Synthetic Complaint Demo','banking77':'Synthetic Query Demo','upload':'User-Uploaded CSV'}
    return {'cfpb':'CFPB Consumer Complaints','banking77':'BANKING77 Customer Queries','upload':'User-Uploaded CSV'}
