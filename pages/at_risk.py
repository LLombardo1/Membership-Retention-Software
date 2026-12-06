import streamlit as st

from backend import flags, queries
from backend.database import get_connection
from page_helpers import STATUSES, require_login, show_empty_state

require_login()

st.title("At-Risk Members")

if queries.count_members() == 0:
    show_empty_state()
else:
    st.write("Most urgent first: severity, then revenue at risk, then the biggest drop in visits.")
    col1, col2 = st.columns(2)
    severities = col1.multiselect("Severity", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
    chosen = col2.multiselect("Status", STATUSES, default=["New", "Confirmed", "Contacted", "Escalated"])

    conn = get_connection()
    flagged = flags.get_ranked_flags(conn, chosen, severities)
    conn.close()

    table = flagged.rename(columns={"name": "Name", "plan": "Plan", "severity": "Severity", "signals": "Signals",
                                    "reason": "Reason", "revenue_at_risk": "Revenue at risk", "status": "Status",
                                    "days_since_last_visit": "Days since last visit"})
    st.dataframe(
        table[["Name", "Plan", "Severity", "Signals", "Reason", "Revenue at risk", "Status", "Days since last visit"]],
        hide_index=True,
        width="stretch",
        column_config={"Revenue at risk": st.column_config.NumberColumn(format="$%d", help="Blank = price unknown")},
    )

    if flagged.empty:
        st.info("No members match these filters.")
    else:
        names = dict(zip(flagged["member_id"], flagged["name"]))
        member_id = st.selectbox("Choose a member", list(names), format_func=names.get)
        if st.button("Open member"):
            st.session_state["selected_member"] = member_id
            st.switch_page("pages/member_detail.py")

st.divider()
if st.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
