import streamlit as st

from backend import queries
from page_helpers import STATUSES, require_login, show_empty_state

require_login()

st.title("At-Risk Members")

if queries.count_members() == 0:
    show_empty_state()
else:
    chosen = st.multiselect("Filter by status", STATUSES, default=["New", "Confirmed", "Contacted", "Escalated"])
    flagged = queries.get_flagged_members(chosen)

    table = flagged.rename(columns={"name": "Name", "status": "Status",
                                    "reason": "Reason", "revenue_at_risk": "Revenue at Risk"})
    st.dataframe(
        table[["Name", "Status", "Reason", "Revenue at Risk"]],
        hide_index=True,
        width="stretch",
        column_config={"Revenue at Risk": st.column_config.NumberColumn(format="$%d")},
    )

    if flagged.empty:
        st.info("No members match this filter.")
    else:
        names = dict(zip(flagged["member_id"], flagged["name"]))
        member_id = st.selectbox("Choose a member", list(names), format_func=names.get)
        if st.button("Open member"):
            st.session_state["selected_member"] = member_id
            st.switch_page("pages/member_detail.py")

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
