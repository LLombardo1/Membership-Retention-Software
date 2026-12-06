# 2_Upload_CSVs.py
# Upload check-in / membership CSV files. Parsing is not built yet.

import streamlit as st
from common import require_login

st.set_page_config(page_title="Upload CSVs", page_icon="📁")
require_login()

st.title("Upload CSVs")
st.write("Upload your check-in and membership exports from your gym software.")

files = st.file_uploader("Choose CSV files", type=["csv"], accept_multiple_files=True)

if files:
    st.success(f"{len(files)} file(s) selected:")
    for f in files:
        st.write(f"- {f.name}")
    # TODO: read the CSVs with pandas and save them to the database
    st.info("Import coming soon")
    if st.button("Go to At-Risk Members"):
        st.switch_page("pages/3_At_Risk_Members.py")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Which files do I need?"):
    st.switch_page("pages/8_Help.py")
