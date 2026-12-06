from contextlib import closing

import pandas as pd
import streamlit as st

from backend import actions, auth
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, page_header, require_login, show_message, stat_row

require_login(owner_only=True)
st.session_state["back_to"] = ("pages/owner_review.py", "Owner Review")  # Member Detail's Back button
username = st.session_state["username"]

page_header("Owner Review", "Follow-ups > Owner Review", ("All Follow-ups", "pages/follow_ups.py"))
show_message()

with closing(get_connection()) as conn:
    waiting = actions.get_tab(conn, "Escalated")
    open_items = [item for tab in ["To do", "Contacted", "Escalated"] for item in actions.get_tab(conn, tab)]
    workload = actions.get_workload(conn)
staff = auth.list_staff()
unassigned = [item for item in open_items if not item["assigned_to"]]

stat_row([("Waiting for Decision", len(waiting), "Escalated by staff"),
          ("Not Assigned", len(unassigned), f"of {len(open_items)} open follow-ups"),
          ("Staff Accounts", len(staff), "Add more under Settings")])

decide_tab, assign_tab, workload_tab = st.tabs(
    [f"Waiting for decision ({len(waiting)})", f"Assign follow-ups ({len(unassigned)})", "Staff workload"])

# 1. Requests from staff (discounts, freezes) that need an answer
with decide_tab:
    if not waiting:
        empty_state("Nothing waiting for a decision.")
    for item in waiting:
        show_card(item, key="review_")

# 2. Who follows up with whom
with assign_tab, st.container(border=True):
    if not staff:
        empty_state("No staff accounts yet. Add one under Settings > Staff accounts.")
    elif not open_items:
        empty_state("No open follow-ups to assign.")
    else:
        col1, col2 = st.columns([1, 2], vertical_alignment="bottom")
        everyone = col1.selectbox("Staff member", staff)
        if unassigned and col2.button(f"Give all {len(unassigned)} unassigned follow-ups to {everyone}"):
            with closing(get_connection()) as conn:
                for item in unassigned:
                    actions.assign(conn, item["flag_id"], username, "Owner", everyone)
            st.session_state["action_message"] = f"Assigned {len(unassigned)} follow-ups to {everyone}"
            st.rerun()

        only_unassigned = st.checkbox("Show only follow-ups that aren't assigned", value=bool(unassigned))
        shown = unassigned if only_unassigned else open_items
        table = pd.DataFrame([{
            "flag_id": item["flag_id"],
            "Member": item["name"],
            "Severity": item["severity"],
            "Revenue at risk": item["revenue_at_risk"],
            "Status": item["status"],
            "Why": item["reason"],
            "Assigned to": item["assigned_to"] or "",
        } for item in shown], columns=["flag_id", "Member", "Severity", "Revenue at risk", "Status", "Why",
                                       "Assigned to"])

        st.caption("Pick a staff member in the Assigned to column, then click Save assignments.")
        version = st.session_state.get("assign_table_version", 0)
        edited = st.data_editor(
            table,
            hide_index=True,
            width="stretch",
            height=min(400, 38 + 35 * max(len(table), 1)),
            disabled=["flag_id", "Member", "Severity", "Revenue at risk", "Status", "Why"],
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
            with closing(get_connection()) as conn:
                for flag_id, person in changes:
                    actions.assign(conn, flag_id, username, "Owner", person)
            st.session_state["assign_table_version"] = version + 1
            st.session_state["action_message"] = f"Saved {len(changes)} assignment(s)"
            st.rerun()

# 3. How much each staff member has on their list
with workload_tab, st.container(border=True):
    if workload.empty:
        empty_state("No staff accounts yet.")
    else:
        st.dataframe(workload, hide_index=True)
