from contextlib import closing

import streamlit as st

from backend import actions, auth, queries
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, money, page_header, require_login, show_message, stat_row

require_login()
username, role = st.session_state["username"], st.session_state["role"]
st.session_state["back_to"] = ("pages/dashboard.py", "Dashboard")  # Member Detail's Back button

button = ("Upload CSVs", "pages/upload.py") if role == "Owner" else None
middle, _ = page_header("Dashboard", "Home > Dashboard", button)
show_message()

# The owner can look at one staff member's follow-ups. Staff only ever see their own.
staff = username
if role == "Owner":
    picked = middle.selectbox("Staff", ["All staff"] + auth.list_staff(), label_visibility="collapsed")
    staff = None if picked == "All staff" else picked

with closing(get_connection()) as conn:
    counts = actions.get_counts(conn, staff)
    due = actions.get_tab(conn, "To do", assigned_to=staff)
    recent = actions.get_recent_changes(conn, 10, staff if role != "Owner" else None)

if role == "Owner":
    stat_row([("Open Flags", counts["open"]), ("High", counts["high"]), ("Follow-ups Due", counts["To do"]),
              ("Revenue at Risk", money(counts["revenue_open"]))])
else:
    stat_row([("Follow-ups Due", counts["To do"]), ("High", counts["high"]),
              ("Contacted This Week", counts["contacted_week"]), ("Done This Week", counts["done_week"])])

left, right = st.columns([2, 1], gap="large")

with left:
    st.subheader("Follow-ups due")
    if queries.count_members() == 0:
        empty_state("No members yet. Upload CSVs to get started.")
    elif not due:
        empty_state("Nothing due.")
    for item in due[:5]:
        show_card(item, key="dash_", compact=True)
    if len(due) > 5 and st.button(f"See all {len(due)}"):
        st.switch_page("pages/follow_ups.py")

with right:
    st.subheader("Recent activity")
    if not recent:
        st.caption("No status changes yet.")
    for change in recent:
        st.markdown(f"**{change['name']}**: {change['status']}  \n"
                    f":gray[{change['username']}, {change['changed_at'][:16]}]")
