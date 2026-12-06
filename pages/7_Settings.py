# 7_Settings.py
# Gym settings like how sensitive the flagging should be. Nothing is saved yet.

import streamlit as st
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

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
