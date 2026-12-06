# 6_Members.py
# Every member in the gym (not just flagged ones), with a simple search.

import streamlit as st
from common import require_login, members_df

st.set_page_config(page_title="Members", page_icon="👥")
require_login()

st.title("All Members")

df = members_df()

# Simple name search
search = st.text_input("Search by name")
if search:
    df = df[df["Name"].str.contains(search, case=False)]

st.dataframe(
    df[["Name", "Plan", "Monthly Fee", "Joined", "Last Visit", "Status"]],
    hide_index=True,
    width="stretch",
)

if not df.empty:
    name = st.selectbox("Choose a member", df["Name"])
    if st.button("Open member"):
        st.session_state["selected_member"] = name
        st.switch_page("pages/4_Member_Detail.py")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Add member"):
    st.info("Coming soon")
