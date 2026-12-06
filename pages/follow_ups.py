from contextlib import closing
import streamlit as st
from backend import actions, auth
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import page_header, require_login, show_message

require_login()
username, role = st.session_state["username"], st.session_state["role"]
title = "Follow-ups" if role == "Owner" else "My Follow-ups"
st.session_state["back_to"] = ("pages/follow_ups.py", title)

page_header(title)
show_message()

staff = username
if role == "Owner":
    staff_names = auth.list_staff()
    pick, give, give_button = st.columns([1.5, 1.5, 1], vertical_alignment="bottom")
    picked = pick.selectbox("Show", ["All staff"] + staff_names)
    staff = None if picked == "All staff" else picked
    if staff_names:
        to = give.selectbox("Give all unassigned to", staff_names)
        if give_button.button("Assign", width="stretch"):
            with closing(get_connection()) as conn:
                assigned_count = actions.assign_all(conn, username, to)
            st.session_state["action_message"] = f"Assigned {assigned_count} follow-ups to {to}"
            if assigned_count:
                st.session_state["followup_status"] = "Assigned"
            st.rerun()
    else:
        give.caption("Add staff accounts under Gym Setup to assign follow-ups.")

with closing(get_connection()) as conn:
    lists = {
        tab: actions.get_tab(conn, tab, assigned_to=None if role == "Owner" and tab == "To do" else staff)
        for tab in actions.TABS
    }
    if role == "Owner":
        lists["To do"] = [item for item in lists["To do"] if not item["assigned_to"]]
        lists = {
            "To do": lists["To do"],
            "Assigned": [item for item in actions.get_open_flags(conn)
                         if item["assigned_to"] and (staff is None or item["assigned_to"] == staff)],
            **{tab: items for tab, items in lists.items() if tab != "To do"},
        }

selected = st.session_state.get("followup_status", "To do")
if selected not in lists:
    selected = "To do"
columns = st.columns(len(lists))
for column, (tab, items) in zip(columns, lists.items()):
    if column.button(f"{tab} ({len(items)})", key=f"followup_tab_{tab}",
                     type="primary" if selected == tab else "secondary", width="stretch"):
        st.session_state["followup_status"] = tab
        st.rerun()

items = lists[selected]
if not items:
    st.info("Nothing here.")
for item in items[:50]:
    show_card(item)
if len(items) > 50:
    st.caption(f"Showing the 50 most urgent of {len(items)}.")
