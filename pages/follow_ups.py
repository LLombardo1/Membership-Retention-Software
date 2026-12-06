from contextlib import closing

import streamlit as st

from backend import actions, auth
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, page_header, require_login, show_message

require_login()
username, role = st.session_state["username"], st.session_state["role"]
title = "Follow-ups" if role == "Owner" else "My Follow-ups"
st.session_state["back_to"] = ("pages/follow_ups.py", title)  # the member page's Back button

page_header(title)
show_message()

# Staff only ever see their own. The owner sees everyone's, can filter, and can hand out the unassigned ones.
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
                st.session_state["action_message"] = f"Assigned {actions.assign_all(conn, username, to)} follow-ups to {to}"
            st.rerun()
    else:
        give.caption("Add staff accounts under Gym Setup to assign follow-ups.")

with closing(get_connection()) as conn:
    lists = {tab: actions.get_tab(conn, tab, assigned_to=staff) for tab in actions.TABS}

for tab, items in zip(st.tabs([f"{name} ({len(items)})" for name, items in lists.items()]), lists.values()):
    with tab:
        if not items:
            empty_state("Nothing here.")
        for item in items[:50]:  # the most urgent 50, so the page stays fast
            show_card(item)
        if len(items) > 50:
            st.caption(f"Showing the 50 most urgent of {len(items)}.")
