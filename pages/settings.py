import streamlit as st

from backend import csv_reader
from backend.csv_columns import TYPE_LABELS
from page_helpers import require_login

require_login()

st.title("Settings")

with st.form("settings_form"):
    st.text_input("Gym name", value="Iron Oak Fitness")
    st.slider("Flag a member after this many weeks with fewer visits", 1, 8, 3)
    st.slider("Flag when visits drop by at least (%)", 10, 90, 50)
    st.checkbox("Email me a weekly summary", value=True)
    if st.form_submit_button("Save settings"):
        st.info("Coming soon")

st.subheader("Saved column mappings")
mappings = csv_reader.list_mappings()

if st.session_state["role"] != "Owner":
    st.info("Only the owner can manage saved column mappings.")
elif mappings.empty:
    st.write("No saved mappings yet. They're created when you match columns on the Upload CSVs page.")
else:
    mappings["record_type"] = mappings["record_type"].map(TYPE_LABELS)
    mappings.columns = ["ID", "Type", "File headers", "Saved by", "Saved at"]
    st.dataframe(mappings, hide_index=True, width="stretch")

    mapping_id = st.selectbox("Mapping to delete", mappings["ID"])
    if st.button("Delete mapping"):
        csv_reader.delete_mapping(int(mapping_id), st.session_state["username"])
        st.rerun()

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
