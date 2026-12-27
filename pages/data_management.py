"""Availability and schemas without mixing the two sources."""
import pandas as pd
import streamlit as st
from components.ui import page_header, pill
from services.data_loading import DATASETS, load_dataset


page_header("Data Management", "Know the evidence behind every product decision.", "System", refresh=True)
selector, _ = st.columns([1.3, 2])
with selector:
    selection = st.selectbox("Data source", ["All datasets", *[spec.name for spec in DATASETS.values()]], key="managed_dataset")
for key, spec in DATASETS.items():
    if selection != "All datasets" and selection != spec.name:
        continue
    result = load_dataset(key)
    with st.container(border=True, key="dataset_" + key):
        left, right = st.columns([4, 1])
        with left:
            st.subheader(spec.name)
            st.caption(spec.description)
        with right:
            pill(result.status, "positive" if result.status == "Available" else "warning")
        st.write(f"**Data source:** {spec.source}")
        st.caption(f"Local file: data/processed/{spec.path.name}")
        if result.frame is not None:
            st.write(f"**{len(result.frame):,} records** · **{len(result.frame.columns)} columns**")
            with st.expander(f"View {len(result.frame.columns)} available columns"):
                schema = pd.DataFrame({"Column": result.frame.columns, "Type": result.frame.dtypes.astype(str).values})
                st.dataframe(schema, hide_index=True, width="stretch")
        if result.message:
            st.info(result.message)
st.caption("CFPB complaints and BANKING77 labelled queries remain separate. Training-query counts are not complaint volume or market demand.")
