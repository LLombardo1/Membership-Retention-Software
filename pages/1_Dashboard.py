# 1_Dashboard.py
# Home page after login: quick numbers and shortcuts.

import streamlit as st

import db
from common import require_login, money, show_empty_state

st.set_page_config(page_title="Dashboard", page_icon="📊")
require_login()

st.title("Dashboard")
st.write(f"Hi {st.session_state['username']}, here is how your members are doing.")

nums = db.get_dashboard_numbers()

# Three summary tiles (all 0 until data is uploaded)
col1, col2, col3 = st.columns(3)
col1.metric("Members flagged", nums["members_flagged"])
col2.metric("Revenue at risk", money(nums["revenue_at_risk"]))
col3.metric("New flags this week", nums["new_flags_this_week"])

if nums["total_members"] == 0:
    show_empty_state()

st.subheader("What do you want to do?")
b1, b2, b3 = st.columns(3)
if b1.button("Upload CSVs", width="stretch"):
    st.switch_page("pages/2_Upload_CSVs.py")
if b2.button("View At-Risk Members", width="stretch"):
    st.switch_page("pages/3_At_Risk_Members.py")
if b3.button("All Members", width="stretch"):
    st.switch_page("pages/6_Members.py")

b4, b5, b6 = st.columns(3)
# Only owners get a shortcut to the owner summary
if st.session_state["role"] == "Owner":
    if b4.button("Owner Summary", width="stretch"):
        st.switch_page("pages/5_Owner_Summary.py")
if b5.button("Settings", width="stretch"):
    st.switch_page("pages/7_Settings.py")
if b6.button("Help", width="stretch"):
    st.switch_page("pages/8_Help.py")
