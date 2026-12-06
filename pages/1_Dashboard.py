# 1_Dashboard.py
# Home page after login: quick numbers and shortcuts.

import streamlit as st
from common import require_login, members_df

st.set_page_config(page_title="Dashboard", page_icon="📊")
require_login()

st.title("Dashboard")
st.write(f"Hi {st.session_state['username']}, here is how your members are doing.")

df = members_df()
# Count everyone who is still being worked on (not dismissed)
flagged = df[df["Status"] != "Dismissed"]

# Three summary tiles (fake numbers for now)
col1, col2, col3 = st.columns(3)
col1.metric("Members flagged", len(flagged))
col2.metric("Revenue at risk", f"${flagged['Revenue at Risk'].sum():,}")
col3.metric("New flags this week", len(df[df["Status"] == "New"]), delta="+1")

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
