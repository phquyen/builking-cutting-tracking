"""Streamlit entry point: `streamlit run app/Home.py`."""

import streamlit as st

st.set_page_config(page_title="Cut / Bulk Tracker")
st.title("Cut / Bulk Tracker")
st.write("Plan, track and forecast a cut, bulk or maintenance phase. Pages are in the sidebar.")
st.info(
    "Not medical advice. Estimates come from population formulas and public food data; "
    "talk to a health professional before large changes to diet or weight."
)
