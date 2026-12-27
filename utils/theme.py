"""Central design tokens and styling; no external fonts or assets."""
from pathlib import Path
import streamlit as st

NAVY = "#0F172A"
TEAL = "#0D9488"
SECONDARY = "#64748B"
BORDER = "#E2E8F0"
AMBER = "#B45309"


def apply_styles():
    css = Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
