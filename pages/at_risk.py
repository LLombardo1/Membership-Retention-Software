from contextlib import closing

import pandas as pd
import streamlit as st

from backend import actions, auth, flags, queries
from backend.database import get_connection
from page_helpers import empty_state, open_member, page_header, require_login, stat_row
from report import run_report_button, show_report

require_login(owner_only=True)
st.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")  # Member Detail's Back button

middle, _ = page_header("At-Risk Members", "Members > At-Risk Members", ("Owner Review", "pages/owner_review.py"))
run_report_button(middle)  # re-run the report without uploading anything
show_report()  # runs here, before the list below is read, so the list is up to date

with closing(get_connection()) as conn:
    items = actions.get_open_flags(conn)

severities = [item["severity"] for item in items]
stat_row([(level, severities.count(level), f"open {level.lower()} flags") for level in actions.SEVERITIES])

if queries.count_members() == 0:
    empty_state("No members yet. Upload CSVs to get started.")
    st.stop()


def visits_per_week(item):
    before, now = item["baseline_visits_per_week"], item["recent_visits_per_week"]
    return "-" if before is None else f"{flags.num(before)} -> {flags.num(now)}"


table = pd.DataFrame([{
    "member_id": item["member_id"],
    "Name": item["name"],
    "Severity": item["severity"],
    "Flag Type": flags.LABELS.get(item["flag_type"], item["flag_type"]),
    "Reason": item["explanation"] if item["explanation_source"] == "ai" and item["explanation"] else item["reason"],
    "Visits/wk": visits_per_week(item),
    "Last Visit": (item["last_visit"] or "")[:10],
    "Revenue at Risk": item["revenue_at_risk"],
    "Assigned": item["assigned_to"] or "Not assigned",
    "Status": item["status"],
} for item in items], columns=["member_id", "Name", "Severity", "Flag Type", "Reason", "Visits/wk", "Last Visit",
                               "Revenue at Risk", "Assigned", "Status"])

with st.container(border=True):
    st.subheader("Open flags")
    col1, col2, col3, col4 = st.columns(4)
    search = col1.text_input("Search name")
    severity = col2.selectbox("Severity", ["All"] + actions.SEVERITIES)
    flag_type = col3.selectbox("Flag type", ["All"] + sorted(table["Flag Type"].dropna().unique()))
    staff = col4.selectbox("Assigned staff", ["All", "Not assigned"] + auth.list_staff())

    # Plain text search, not a pattern
    if search:
        table = table[table["Name"].str.contains(search.strip(), case=False, regex=False)]
    if severity != "All":
        table = table[table["Severity"] == severity]
    if flag_type != "All":
        table = table[table["Flag Type"] == flag_type]
    if staff != "All":
        table = table[table["Assigned"] == staff]
    table = table.reset_index(drop=True)

    if table.empty:
        empty_state("No open flags match these filters." if items else "No open flags. Nobody is at risk right now.")
    else:
        st.caption(f"{len(table)} flags, most urgent first. Click a row to open the member.")
        picked = st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=min(600, 38 + 35 * len(table)),
            on_select="rerun",
            selection_mode="single-row",
            column_config={
                "member_id": None,  # hidden
                "Reason": st.column_config.TextColumn(width="large"),
                "Visits/wk": st.column_config.TextColumn(help="Before (8-week baseline) -> now (last 3 weeks)"),
                "Revenue at Risk": st.column_config.NumberColumn(format="$%d", help="Blank = price unknown"),
            },
            key="at_risk_table",
        )
        if picked.selection.rows:
            open_member(table.iloc[picked.selection.rows[0]]["member_id"])
