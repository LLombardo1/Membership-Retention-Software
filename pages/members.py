import streamlit as st

from backend import queries
from page_helpers import open_member, require_login, show_empty_state

require_login(owner_only=True)
st.session_state["back_to"] = "pages/members.py"  # Member Detail's Back button returns here

st.title("All Members")

if queries.count_members() == 0:
    show_empty_state()
    st.stop()

members = queries.get_all_members()
col1, col2, col3, col4 = st.columns([2, 2, 2, 1])
search = col1.text_input("Search by name")
plans = col2.multiselect("Plan", sorted(members["plan"].dropna().unique()))
statuses = col3.multiselect("Status", sorted(members["status"].dropna().unique()))
at_risk_only = col4.checkbox("At risk only")

# Filters (plain text search, not a pattern)
if search:
    members = members[members["name"].str.contains(search.strip(), case=False, regex=False)]
if plans:
    members = members[members["plan"].isin(plans)]
if statuses:
    members = members[members["status"].isin(statuses)]
if at_risk_only:
    members = members[members["at_risk"].notna()]
members = members.reset_index(drop=True)

st.caption(f"{len(members):,} members. Click a row, then Open member.")
if members.empty:
    st.info("No members match these filters.")
    st.stop()

table = members.assign(last_visit=members["last_visit"].str[:10]).rename(columns={
    "name": "Name", "plan": "Plan", "monthly_price": "Monthly fee", "join_date": "Joined",
    "last_visit": "Last visit", "status": "Status", "at_risk": "At risk"})
picked = st.dataframe(
    table[["Name", "Plan", "Monthly fee", "Status", "Joined", "Last visit", "At risk"]],
    hide_index=True,
    width="stretch",
    height=600,
    on_select="rerun",
    selection_mode="single-row",
    column_config={"Monthly fee": st.column_config.NumberColumn(format="$%.2f", help="Blank = price unknown"),
                   "At risk": st.column_config.TextColumn(help="Severity of their open flag")},
    key="members_table",
)

rows = picked.selection.rows
if rows:
    member = members.iloc[rows[0]]
    if st.button(f"Open member: {member['name']}", type="primary"):
        open_member(member["member_id"])
