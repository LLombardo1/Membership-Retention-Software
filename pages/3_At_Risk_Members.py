# 3_At_Risk_Members.py
# Table of flagged members, filter by status, and open one member.

import streamlit as st
from common import require_login, members_df, STATUSES

st.set_page_config(page_title="At-Risk Members", page_icon="⚠️")
require_login()

st.title("At-Risk Members")

df = members_df()

# Status filter (default: everything except Dismissed)
chosen = st.multiselect("Filter by status", STATUSES, default=["New", "Confirmed", "Contacted", "Escalated"])
df = df[df["Status"].isin(chosen)]

# Biggest revenue at risk first
df = df.sort_values("Revenue at Risk", ascending=False)

st.dataframe(
    df[["Name", "Status", "Reason", "Revenue at Risk"]],
    hide_index=True,
    width="stretch",
)

if df.empty:
    st.info("No members match this filter.")
else:
    # Pick a member and open their detail page
    name = st.selectbox("Choose a member", df["Name"])
    if st.button("Open member"):
        st.session_state["selected_member"] = name
        st.switch_page("pages/4_Member_Detail.py")

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
