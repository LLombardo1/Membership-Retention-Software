# 3_At_Risk_Members.py
# Table of flagged members, filter by status, and open one member.

import streamlit as st

import db
from common import require_login, STATUSES, show_empty_state

st.set_page_config(page_title="At-Risk Members", page_icon="⚠️")
require_login()

st.title("At-Risk Members")

if db.count_members() == 0:
    show_empty_state()
else:
    # Status filter (default: everything except Dismissed)
    chosen = st.multiselect("Filter by status", STATUSES, default=["New", "Confirmed", "Contacted", "Escalated"])

    # Already sorted by revenue at risk, biggest first
    df = db.get_flagged_members(chosen)

    table = df.rename(columns={"name": "Name", "status": "Status",
                               "reason": "Reason", "revenue_at_risk": "Revenue at Risk"})
    st.dataframe(
        table[["Name", "Status", "Reason", "Revenue at Risk"]],
        hide_index=True,
        width="stretch",
        column_config={"Revenue at Risk": st.column_config.NumberColumn(format="$%d")},
    )

    if df.empty:
        st.info("No members match this filter.")
    else:
        # Pick a member (by id) and open their detail page; show names in the list
        names = dict(zip(df["member_id"], df["name"]))
        member_id = st.selectbox("Choose a member", list(names), format_func=lambda i: names[i])
        if st.button("Open member"):
            st.session_state["selected_member"] = member_id
            st.switch_page("pages/4_Member_Detail.py")

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
