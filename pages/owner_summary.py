import streamlit as st

from backend import actions, database, queries
from backend.database import get_connection
from flag_cards import show_card, show_message
from page_helpers import money, require_login

require_login(owner_only=True)

st.title("Owner Summary")
show_message()

conn = get_connection()
waiting = actions.get_tab(conn, "Waiting on owner")
counts = actions.get_counts(conn)
conn.close()

st.subheader(f"Waiting for your decision ({len(waiting)})")
if not waiting:
    st.success("Nothing waiting for a decision.")
for item in waiting:
    show_card(item)

st.subheader("Follow-ups")
col1, col2, col3, col4 = st.columns(4)
col1.metric("To do", counts["To do"])
col2.metric("Followed up", counts["Followed up"])
col3.metric("Waiting on owner", counts["Waiting on owner"])
col4.metric("Revenue at risk (open)", money(counts["revenue_open"]))
col1, col2, col3, col4 = st.columns(4)
col1.metric("Re-engaged", counts["Re-engaged"])
col2.metric("Canceled", counts["Canceled"])
col3.metric("Dismissed", counts["Dismissed"])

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
