import streamlit as st

from backend import actions, queries
from backend.database import get_connection
from flag_cards import show_card, show_message
from page_helpers import require_login, show_empty_state

require_login(owner_only=True)
st.session_state["back_to"] = "pages/at_risk.py"  # Member Detail's Back button returns here

st.title("At-Risk Members")
st.caption("The app never contacts members. Call or talk to them yourself, then record what happened here.")

if queries.count_members() == 0:
    show_empty_state()
else:
    show_message()
    col1, col2 = st.columns(2)
    severities = col1.multiselect("Severity", actions.SEVERITIES, default=actions.SEVERITIES)
    search = col2.text_input("Search by name")

    conn = get_connection()
    lists = {tab: actions.get_tab(conn, tab, severities, search) for tab in actions.TABS}
    conn.close()

    # Most urgent first in every tab: severity, then revenue at risk
    for tab, (name, items) in zip(st.tabs([f"{name} ({len(items)})" for name, items in lists.items()]), lists.items()):
        with tab:
            if not items:
                st.info("Nothing here.")
            for item in items:
                show_card(item)
