# 7_Settings.py
# Gym settings like how sensitive the flagging should be. Nothing is saved yet.

import streamlit as st

import importer
from common import require_login

st.set_page_config(page_title="Settings", page_icon="⚙️")
require_login()

st.title("Settings")

with st.form("settings_form"):
    st.text_input("Gym name", value="Iron Oak Fitness")
    st.slider("Flag a member after this many weeks with fewer visits", 1, 8, 3)
    st.slider("Flag when visits drop by at least (%)", 10, 90, 50)
    st.checkbox("Email me a weekly summary", value=True)
    saved = st.form_submit_button("Save settings")

if saved:
    # TODO: save these to the database
    st.info("Coming soon")

# Column mappings saved from the Upload CSVs page
st.subheader("Saved column mappings")
if st.session_state["role"] != "Owner":
    st.info("Only the owner can manage saved column mappings.")
else:
    mappings = importer.list_mappings()
    if mappings.empty:
        st.write("No saved mappings yet. They're created when you match columns on the Upload CSVs page.")
    else:
        mappings["record_type"] = mappings["record_type"].map(importer.TYPE_LABELS)
        st.dataframe(
            mappings.rename(columns={"record_type": "Type", "header_signature": "File headers",
                                     "created_by": "Saved by", "created_at": "Saved at"}),
            hide_index=True,
            width="stretch",
        )
        labels = {row["id"]: f"#{row['id']} {row['record_type']}: {row['header_signature']}"
                  for _, row in mappings.iterrows()}
        mapping_id = st.selectbox("Mapping to delete", list(labels), format_func=labels.get)
        if st.button("Delete mapping"):
            importer.delete_mapping(int(mapping_id), st.session_state["username"])
            st.success("Mapping deleted.")
            st.rerun()

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
