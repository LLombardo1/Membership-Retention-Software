import streamlit as st

from backend import actions
from backend.database import get_connection
from flag_cards import show_card, show_message
from page_helpers import require_login

require_login()
username = st.session_state["username"]

st.title("My Follow-ups")
st.caption("Members the owner asked you to follow up with, most urgent first. The app never contacts members: "
           "call or talk to them yourself, then record what happened here.")
show_message()

conn = get_connection()
lists = {tab: actions.get_tab(conn, tab, assigned_to=username) for tab in actions.TABS}
conn.close()

for tab, (name, items) in zip(st.tabs([f"{name} ({len(items)})" for name, items in lists.items()]), lists.items()):
    with tab:
        if not items:
            st.info("Nothing here." if name != "To do" else "You're all caught up. Nothing assigned to you yet.")
        for item in items:
            show_card(item, profile_button=False)  # staff don't open member profiles
