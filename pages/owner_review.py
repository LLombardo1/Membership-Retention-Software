import pandas as pd
import streamlit as st

from backend import actions, auth
from backend.database import get_connection
from flag_cards import show_card, show_message
from page_helpers import require_login

require_login(owner_only=True)
st.session_state["back_to"] = "pages/owner_review.py"  # Member Detail's Back button returns here
username = st.session_state["username"]

st.title("Owner Review")
show_message()

conn = get_connection()
waiting = actions.get_tab(conn, "Waiting on owner")
open_items = [item for tab in ["To do", "Followed up", "Waiting on owner"] for item in actions.get_tab(conn, tab)]
workload = actions.get_workload(conn)
conn.close()
staff = auth.list_staff()

# 1. Requests from staff (discounts, freezes) that need an answer
st.subheader(f"Waiting for your decision ({len(waiting)})")
if not waiting:
    st.success("Nothing waiting for a decision.")
for item in waiting:
    show_card(item, key="review_")

# 2. Who follows up with whom
unassigned = [item for item in open_items if not item["assigned_to"]]
st.subheader(f"Assign follow-ups ({len(unassigned)} not assigned)")
if not staff:
    st.info("Add a staff account under Settings > Staff accounts first.")
elif not open_items:
    st.info("No open follow-ups to assign.")
else:
    col1, col2 = st.columns([1, 2])
    everyone = col1.selectbox("Staff member", staff)
    if unassigned and col2.button(f"Give all {len(unassigned)} unassigned follow-ups to {everyone}"):
        conn = get_connection()
        for item in unassigned:
            actions.assign(conn, item["flag_id"], username, "Owner", everyone)
        conn.close()
        st.session_state["action_message"] = f"Assigned {len(unassigned)} follow-ups to {everyone}"
        st.rerun()

    only_unassigned = st.checkbox("Show only follow-ups that aren't assigned", value=bool(unassigned))
    shown = unassigned if only_unassigned else open_items
    table = pd.DataFrame([{
        "flag_id": item["flag_id"],
        "Member": item["name"],
        "Severity": item["severity"],
        "Revenue at risk": item["revenue_at_risk"],
        "Now in": actions.tab_of(item["status"], item["outcome"]),
        "Why": item["reason"],
        "Assigned to": item["assigned_to"] or "",
    } for item in shown], columns=["flag_id", "Member", "Severity", "Revenue at risk", "Now in", "Why", "Assigned to"])

    st.caption("Pick a staff member in the Assigned to column, then click Save assignments.")
    version = st.session_state.get("assign_table_version", 0)
    edited = st.data_editor(
        table,
        hide_index=True,
        width="stretch",
        height=400,
        disabled=["flag_id", "Member", "Severity", "Revenue at risk", "Now in", "Why"],
        column_config={
            "flag_id": None,  # hidden
            "Revenue at risk": st.column_config.NumberColumn(format="$%d", help="Blank = price unknown"),
            "Assigned to": st.column_config.SelectboxColumn(options=[""] + staff),
        },
        key=f"assign_table_{version}",
    )
    if st.button("Save assignments", type="primary"):
        changes = [(int(row["flag_id"]), row["Assigned to"]) for (_, row), (_, old) in
                   zip(edited.iterrows(), table.iterrows()) if (row["Assigned to"] or "") != old["Assigned to"]]
        conn = get_connection()
        for flag_id, person in changes:
            actions.assign(conn, flag_id, username, "Owner", person)
        conn.close()
        st.session_state["assign_table_version"] = version + 1
        st.session_state["action_message"] = f"Saved {len(changes)} assignment(s)"
        st.rerun()

# 3. How much each staff member has on their list
st.subheader("Staff workload")
if workload.empty:
    st.info("No staff accounts yet.")
else:
    st.dataframe(workload, hide_index=True, width="stretch")
