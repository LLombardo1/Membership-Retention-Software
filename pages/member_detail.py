import streamlit as st

from backend import queries
from page_helpers import money, require_login

require_login()

st.title("Member Detail")

member = queries.get_member(st.session_state.get("selected_member"))
if member is None:
    st.info("No member selected yet. Pick one from the At-Risk Members list.")
    if st.button("Go to At-Risk Members"):
        st.switch_page("pages/at_risk.py")
    st.stop()

flag = member["flag"]

st.header(member["name"])
col1, col2 = st.columns(2)
col1.write(f"**Status:** {flag['status'] if flag else 'Not flagged'}")
if member["monthly_price"] is not None:
    price = f"{money(member['monthly_price'])}/month"
elif member["plan_price"] is not None:
    price = f"{money(member['plan_price'])}/month, from plan prices"
else:
    price = "price unknown"
col1.write(f"**Plan:** {member['plan'] or '-'} ({price})")
col2.write(f"**Joined:** {member['join_date'] or '-'}")
col2.write(f"**Last visit:** {member['last_visit'] or 'No visits yet'}")
col2.metric("Revenue at risk", money(flag["revenue_at_risk"] if flag else 0))

st.subheader("Visits per week")
visits = queries.get_weekly_visits(member["member_id"])
if visits.empty:
    st.info("No check-ins uploaded yet.")
else:
    st.line_chart(visits.set_index("Week"))

st.subheader("Why this member was flagged")
if flag:
    st.write(flag["reason"] or "No reason recorded.")
else:
    st.write("This member has not been flagged.")

st.subheader("Actions")
for column, label in zip(st.columns(4), ["Confirm", "Dismiss", "Mark Contacted", "Escalate"]):
    if column.button(label, width="stretch"):
        st.info("Coming soon")

st.divider()
if st.button("Back to list"):
    st.switch_page("pages/at_risk.py")
