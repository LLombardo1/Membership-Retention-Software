# 5_Owner_Summary.py
# Owner view: approve escalations, see outcomes and recent activity.

import streamlit as st

import db
from common import require_login, money

st.set_page_config(page_title="Owner Summary", page_icon="📋")
require_login(owner_only=True)

st.title("Owner Summary")

# Escalated members waiting for an owner decision
st.subheader("Escalated members")
escalated = db.get_escalated()
if escalated.empty:
    st.success("Nothing waiting for approval.")
for _, m in escalated.iterrows():
    st.write(f"**{m['name']}** - {money(m['revenue_at_risk'])} at risk")
    st.write(m["reason"] or "No reason recorded.")
    c1, c2 = st.columns(2)
    if c1.button("Approve", key=f"approve_{m['flag_id']}"):
        st.info("Coming soon")
    if c2.button("Decline", key=f"decline_{m['flag_id']}"):
        st.info("Coming soon")

# Outcome counts from the flags table
st.subheader("Outcomes this month")
outcomes = db.get_outcome_counts()
o1, o2 = st.columns(2)
o1.metric("Re-engaged", outcomes["Re-engaged"])
o2.metric("Canceled", outcomes["Canceled"])

# Activity log from the audit_log table
st.subheader("Activity log")
log = db.get_recent_activity(limit=20)
if log.empty:
    st.info("No activity yet.")
else:
    log = log.rename(columns={"created_at": "Date", "username": "User",
                              "action": "Action", "details": "Details"})
    st.dataframe(log, hide_index=True, width="stretch")

# Danger zone: wipe all member data (users and the activity log are kept)
st.subheader("Clear data")
st.write("Deletes all members, check-ins, flags and imports. Login accounts are kept.")
sure = st.checkbox("Yes, I want to delete all member data")
if st.button("Clear data", disabled=not sure):
    db.reset_db()
    db.log_action(st.session_state["username"], "cleared all data")
    st.session_state.pop("selected_member", None)
    st.success("All member data was deleted.")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("View At-Risk Members"):
    st.switch_page("pages/3_At_Risk_Members.py")
