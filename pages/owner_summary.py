import streamlit as st

from backend import database, queries
from page_helpers import money, require_login

require_login(owner_only=True)

st.title("Owner Summary")

st.subheader("Escalated members")
escalated = queries.get_escalated()
if escalated.empty:
    st.success("Nothing waiting for approval.")
for _, member in escalated.iterrows():
    st.write(f"**{member['name']}** - {money(member['revenue_at_risk'])} at risk")
    st.write(member["reason"] or "No reason recorded.")
    col1, col2 = st.columns(2)
    if col1.button("Approve", key=f"approve_{member['flag_id']}"):
        st.info("Coming soon")
    if col2.button("Decline", key=f"decline_{member['flag_id']}"):
        st.info("Coming soon")

st.subheader("Outcomes this month")
outcomes = queries.get_outcome_counts()
col1, col2 = st.columns(2)
col1.metric("Re-engaged", outcomes["Re-engaged"])
col2.metric("Canceled", outcomes["Canceled"])

st.subheader("Activity log")
log = queries.get_recent_activity()
if log.empty:
    st.info("No activity yet.")
else:
    log.columns = ["Date", "User", "Action", "Details"]
    st.dataframe(log, hide_index=True, width="stretch")

st.subheader("Clear data")
st.write("Deletes all members, check-ins, flags and imports. Login accounts are kept.")
confirmed = st.checkbox("Yes, I want to delete all member data")
if st.button("Clear data", disabled=not confirmed):
    database.delete_all_data()
    queries.log_action(st.session_state["username"], "cleared all data")
    st.session_state.pop("selected_member", None)
    st.session_state.pop("import_result", None)
    st.session_state.pop("flag_result", None)
    st.success("All member data was deleted.")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
if col2.button("View At-Risk Members"):
    st.switch_page("pages/at_risk.py")
