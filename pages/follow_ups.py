from contextlib import closing

import streamlit as st

from backend import actions, auth
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, page_header, require_login, show_message, stat_row

require_login()
username, role = st.session_state["username"], st.session_state["role"]
title = "All Follow-ups" if role == "Owner" else "My Follow-ups"
st.session_state["back_to"] = ("pages/follow_ups.py", title)  # Member Detail's Back button

page_header(title, "Follow-ups > " + title if role == "Owner" else "My Work > My Follow-ups")
show_message()
st.caption("The app never contacts members. Call or talk to them yourself, then record what happened here.")

# Staff only ever see their own follow-ups. The owner sees everyone's and can filter.
col1, col2, col3 = st.columns(3)
search = col1.text_input("Search name")
severities = col2.multiselect("Severity", actions.SEVERITIES, default=actions.SEVERITIES)
staff = username
if role == "Owner":
    picked = col3.selectbox("Assigned staff", ["All staff"] + auth.list_staff())
    staff = None if picked == "All staff" else picked

with closing(get_connection()) as conn:
    lists = {tab: actions.get_tab(conn, tab, severities, search, assigned_to=staff) for tab in actions.TABS}

stat_row([(tab, len(items), {"To do": "New or Confirmed", "Contacted": "Waiting to hear back",
                              "Escalated": "Waiting on the owner", "Done": "Closed or dismissed"}[tab])
          for tab, items in lists.items()])

# Most urgent first in every tab: severity, then revenue at risk
for tab, (name, items) in zip(st.tabs([f"{name} ({len(items)})" for name, items in lists.items()]), lists.items()):
    with tab:
        if not items:
            empty_state("Nothing assigned to you here yet." if role != "Owner" else "Nothing here.")
        for item in items:
            show_card(item)
