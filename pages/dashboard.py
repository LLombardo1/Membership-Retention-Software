from contextlib import closing

import streamlit as st

from backend import actions, auth, prices, queries
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, money, page_header, require_login, show_message, stat_row

require_login()
username, role = st.session_state["username"], st.session_state["role"]
st.session_state["back_to"] = ("pages/dashboard.py", "Dashboard")  # the member page's Back button

middle, _ = page_header("Dashboard", ("Follow-ups" if role == "Owner" else "My Follow-ups", "pages/follow_ups.py"))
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
    plans = prices.memberships()
    stat_row([("Open Flags", counts["open"]), ("High", counts["high"]), ("Follow-ups Due", counts["To do"]),
              ("Membership Revenue / Month", money(plans["per_month"].sum())),
              ("Revenue at Risk / Year", money(counts["revenue_open"]))])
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


# ---------- money (owner only: staff never see money) ----------

if role == "Owner" and queries.count_members():
    st.divider()
    st.subheader("Money")
    by_month, by_plan = st.columns(2, gap="large")

    with by_month:
        st.markdown("**Money taken each month**")
        months = prices.money_by_month()
        if months.empty:
            st.caption("No purchases uploaded yet.")
        else:
            months = months.rename(columns={"month": "Month", "memberships": "Memberships", "other": "Other sales",
                                            "total": "Total"})
            st.bar_chart(months, x="Month", y=["Memberships", "Other sales"], height=250)
            st.dataframe(months, hide_index=True, width="stretch", column_config={
                name: st.column_config.NumberColumn(format="dollar") for name in ["Memberships", "Other sales", "Total"]})

    with by_plan:
        st.markdown("**Memberships**")
        plans = plans.rename(columns={"plan": "Plan", "members": "Active members", "price": "Price / month",
                                      "per_month": "Revenue / month", "at_risk": "At risk",
                                      "revenue_at_risk": "Revenue at risk / year"})
        st.dataframe(plans, hide_index=True, width="stretch", column_config={
            name: st.column_config.NumberColumn(format="dollar")
            for name in ["Price / month", "Revenue / month", "Revenue at risk / year"]})
        st.caption(f"{int(plans['Active members'].sum())} active members, "
                   f"{money(plans['Revenue / month'].sum())} a month. A blank price means it isn't set in "
                   "Gym Setup > Plan prices.")
