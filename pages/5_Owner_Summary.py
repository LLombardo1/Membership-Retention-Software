# 5_Owner_Summary.py
# Owner view: approve escalations, see outcomes and recent activity.

import pandas as pd
import streamlit as st
from common import require_login, members_df

st.set_page_config(page_title="Owner Summary", page_icon="📋")
require_login()

st.title("Owner Summary")

# Staff can look, but this page is meant for owners
if st.session_state["role"] != "Owner":
    st.info("This page is meant for owners. You are viewing it as Staff.")

# Escalated members waiting for an owner decision
st.subheader("Escalated members")
df = members_df()
escalated = df[df["Status"] == "Escalated"]
if escalated.empty:
    st.success("Nothing waiting for approval.")
for _, m in escalated.iterrows():
    st.write(f"**{m['Name']}** - ${m['Revenue at Risk']:,} at risk")
    st.write(m["Reason"])
    c1, c2 = st.columns(2)
    if c1.button("Approve", key=f"approve_{m['Name']}"):
        st.info("Coming soon")
    if c2.button("Decline", key=f"decline_{m['Name']}"):
        st.info("Coming soon")

# Outcome counts (fake)
st.subheader("Outcomes this month")
o1, o2 = st.columns(2)
o1.metric("Re-engaged", 7)
o2.metric("Canceled", 2)

# Fake activity log
st.subheader("Activity log")
log = pd.DataFrame([
    {"Date": "2026-12-04", "User": "sam (Staff)", "Action": "Marked Aisha Khan as Contacted"},
    {"Date": "2026-12-03", "User": "sam (Staff)", "Action": "Escalated Tom Nguyen"},
    {"Date": "2026-12-02", "User": "alex (Owner)", "Action": "Dismissed Carlos Diaz"},
    {"Date": "2026-12-01", "User": "sam (Staff)", "Action": "Confirmed James Carter"},
    {"Date": "2026-11-30", "User": "alex (Owner)", "Action": "Uploaded checkins_nov.csv"},
])
st.dataframe(log, hide_index=True, width="stretch")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("View At-Risk Members"):
    st.switch_page("pages/3_At_Risk_Members.py")
