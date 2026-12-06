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
middle, _ = page_header(f"Hey, {username}", "Here's today's retention status.", button)
show_message()

# The owner can look at one staff member's follow-ups. Staff always see only their own.
if role == "Owner":
    picked = middle.selectbox("Staff", ["All staff"] + auth.list_staff(), label_visibility="collapsed")
    staff = None if picked == "All staff" else picked
else:
    staff = username

with closing(get_connection()) as conn:
    counts = actions.get_counts(conn, staff)
    due = actions.get_tab(conn, "To do", assigned_to=staff)
    recent = actions.get_recent_changes(conn, 10, staff if role != "Owner" else None)

if role == "Owner":
    stat_row([("Open Flags", counts["open"], "Not dismissed or closed"),
              ("High Risk", counts["high"], "Open flags marked High"),
              ("Follow-ups Due", counts["To do"], f"{counts['Unassigned']} not assigned yet"),
              ("Revenue at Risk", money(counts["revenue_open"]), "Monthly price x 12, open flags")])
else:
    stat_row([("My Follow-ups Due", counts["To do"], "New or Confirmed"),
              ("My High Risk", counts["high"], "Open and marked High"),
              ("Contacted This Week", counts["contacted_week"], "Follow-ups you recorded"),
              ("Done This Week", counts["done_week"], "Dismissed, re-engaged or canceled")])

left, middle, right = st.columns([2, 1.3, 1])

with left.container(border=True):
    st.subheader("Today's Follow-ups")
    if queries.count_members() == 0:
        empty_state("No members yet. Upload CSVs to get started.")
    elif not due:
        empty_state("Nothing due. You're all caught up." if role != "Owner" else "No follow-ups due.")
    for item in due[:5]:
        show_card(item, key="dash_", compact=True)
    if len(due) > 5 and st.button(f"See all {len(due)}"):
        st.switch_page("pages/follow_ups.py")

with middle.container(border=True):
    st.subheader(f"Recent Activity ({len(recent)})")
    if not recent:
        empty_state("No status changes yet.")
    for n, change in enumerate(recent):
        if n:
            st.divider()
        st.markdown(f"**{change['name']}** &nbsp; {change['status'].upper()}")
        st.caption(f"by {change['username']} at {change['changed_at'][:16]}")

with right.container(border=True):
    st.subheader("Summary")
    period = st.selectbox("Period", ["This month", "All time"], label_visibility="collapsed")
    with closing(get_connection()) as conn:
        summary = actions.get_status_summary(conn, this_month=period == "This month")
    for label, number in summary.items():
        name, value = st.columns([3, 1])
        name.write(label)
        value.write(f"**{number}**")
