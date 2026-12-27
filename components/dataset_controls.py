"""One compact selector, shared with dataset cards and explicit activation."""
import streamlit as st
from services.dataset_manager import SOURCE_LABELS, switch_dataset
from services.runtime_config import source_labels


def use_source(source):
    switch_dataset(st.session_state, source)
    st.session_state.source_choice = source


def selector_changed():
    source = st.session_state.source_choice
    if source is None:
        st.session_state.source_choice = st.session_state.get('active_source')
        return
    if source == 'upload' and not st.session_state.get('uploaded_dataset'):
        st.session_state.source_notice = 'Upload and activate a CSV on Data Sources first.'
        st.session_state.source_choice = st.session_state.get('active_source')
        return
    switch_dataset(st.session_state, source)


def dataset_selector(default_source='cfpb'):
    labels=source_labels()
    with st.sidebar:
        st.selectbox('Active Dataset', list(SOURCE_LABELS), index=None, key='source_choice',
                     format_func=lambda source: labels[source], placeholder=labels[default_source] + ' (page default)', on_change=selector_changed,
                     help='Page defaults are complaint records on dashboards and labelled queries in Customer Explorer. Built-in public datasets are synthetic. A choice applies across pages.')
        if not st.session_state.get('active_source'):
            st.caption('Active page default: ' + labels[default_source])
        else:
            st.caption('Active: ' + labels[st.session_state.active_source])
        if st.session_state.get('source_notice'):
            st.info(st.session_state.pop('source_notice'))
