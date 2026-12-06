import pandas as pd
import streamlit as st

from backend import actions, queries
from backend.database import get_connection
from page_helpers import money, require_login, show_empty_state

require_login()

st.title("Dashboard")
st.write(f"Hi {st.session_state['username']}, here is how your members are doing.")

gym = queries.get_gym_numbers()
st.subheader("Your gym")
col1, col2, col3 = st.columns(3)
col1.metric("Total members", f"{gym['total']:,}")
col2.metric("Active members", f"{gym['active']:,}")
col3.metric("Visits (last 30 days)", f"{gym['visits_30_days']:,}")

st.subheader("Income")
income = queries.get_income_by_month()
if income.empty:
    st.metric("Membership income (expected per month)", money(gym["income"]))
    st.caption("This comes from your members' prices. Upload a payments export to see what was actually paid.")
else:
    latest = income.iloc[0]
    month = pd.to_datetime(latest["Month"]).strftime("%B %Y")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric(f"Total income ({month})", money(latest["Total"]))
    col2.metric("Membership", money(latest["Membership"]))
    col3.metric("Other sales", money(latest["Other sales"]))
    col4.metric("Expected membership", money(gym["income"]),
                help="What active members should pay each month, from their prices.")
if gym["unpriced"]:
    st.caption(f"{gym['unpriced']} active members have no price, so expected membership income is missing them. "
               "Add prices under Settings > Plan Prices.")

if not income.empty:
    with st.expander("Income by month"):
        table = income.copy()
        table["Month"] = pd.to_datetime(table["Month"]).dt.strftime("%B %Y")
        for column in ["Membership", "Other sales", "Total"]:
            table[column] = table[column].map(money)
        st.dataframe(table, hide_index=True, width="stretch")
if gym["total"]:
    with st.expander("Members and expected income by plan"):
        plans = queries.get_plan_breakdown()
        plans["Expected monthly income"] = plans["Expected monthly income"].map(lambda amount: "-" if pd.isna(amount) else money(amount))
        st.dataframe(plans, hide_index=True, width="stretch")

conn = get_connection()
counts = actions.get_counts(conn)
conn.close()
st.subheader("Members at risk")
col1, col2, col3, col4 = st.columns(4)
col1.metric("To do", counts["To do"])
col2.metric("Followed up", counts["Followed up"])
col3.metric("Waiting on owner", counts["Waiting on owner"])
col4.metric("Revenue at risk (open)", money(counts["revenue_open"]))
col1, col2, col3, col4 = st.columns(4)
col1.metric("Re-engaged", counts["Re-engaged"])
col2.metric("Canceled", counts["Canceled"])
col3.metric("Dismissed", counts["Dismissed"])
col4.metric("New flags this week", counts["new_this_week"])

if gym["total"] == 0:
    show_empty_state()

st.subheader("What do you want to do?")
col1, col2, col3 = st.columns(3)
if col1.button("Upload CSVs", width="stretch"):
    st.switch_page("pages/upload.py")
if col2.button("View At-Risk Members", width="stretch"):
    st.switch_page("pages/at_risk.py")
if col3.button("All Members", width="stretch"):
    st.switch_page("pages/members.py")

col1, col2, col3 = st.columns(3)
if st.session_state["role"] == "Owner":
    if col1.button("Owner Summary", width="stretch"):
        st.switch_page("pages/owner_summary.py")
if col2.button("Settings", width="stretch"):
    st.switch_page("pages/settings.py")
if col3.button("Help", width="stretch"):
    st.switch_page("pages/help.py")
