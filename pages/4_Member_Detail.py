# 4_Member_Detail.py
# Details for one member plus the actions staff can take.

import streamlit as st

import db
from common import require_login, money

st.set_page_config(page_title="Member Detail", page_icon="👤")
require_login()

st.title("Member Detail")

# Make sure a member was picked on the At-Risk or Members page first
member = db.get_member(st.session_state.get("selected_member"))
if member is None:
    st.info("No member selected yet. Pick one from the At-Risk Members list.")
    if st.button("Go to At-Risk Members"):
        st.switch_page("pages/3_At_Risk_Members.py")
    st.stop()

flag = member["flag"]  # latest flag, or None if never flagged

st.header(member["name"])

# Basic info in two columns
col1, col2 = st.columns(2)
col1.write(f"**Status:** {flag['status'] if flag else 'Not flagged'}")
col1.write(f"**Plan:** {member['plan'] or '-'} ({money(member['monthly_price'])}/month)")
col1.write(f"**Email:** {member['email'] or '-'}")
col2.write(f"**Joined:** {member['join_date'] or '-'}")
col2.write(f"**Last visit:** {member['last_visit'] or 'No visits yet'}")
col2.metric("Revenue at risk", money(flag["revenue_at_risk"] if flag else 0))

# Visits-per-week chart for the last 8 weeks
st.subheader("Visits per week")
visits = db.get_weekly_visits(member["member_id"], weeks=8)
if visits.empty:
    st.info("No check-ins uploaded yet.")
else:
    st.line_chart(visits.set_index("Week"))

st.subheader("Why this member was flagged")
if flag:
    st.write(flag["reason"] or "No reason recorded.")
else:
    st.write("This member has not been flagged.")

# Action buttons (not wired up yet)
st.subheader("Actions")
a1, a2, a3, a4 = st.columns(4)
if a1.button("Confirm", width="stretch"):
    st.info("Coming soon")
if a2.button("Dismiss", width="stretch"):
    st.info("Coming soon")
if a3.button("Mark Contacted", width="stretch"):
    st.info("Coming soon")
if a4.button("Escalate", width="stretch"):
    st.info("Coming soon")

st.divider()
if st.button("Back to list"):
    st.switch_page("pages/3_At_Risk_Members.py")
