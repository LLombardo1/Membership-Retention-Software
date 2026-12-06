import streamlit as st

from backend import queries
from page_helpers import money, require_login, show_empty_state

require_login()

st.title("Dashboard")
st.write(f"Hi {st.session_state['username']}, here is how your members are doing.")

numbers = queries.get_dashboard_numbers()
col1, col2, col3 = st.columns(3)
col1.metric("Members flagged", numbers["members_flagged"])
col2.metric("Revenue at risk", money(numbers["revenue_at_risk"]))
col3.metric("New flags this week", numbers["new_flags_this_week"])

if numbers["total_members"] == 0:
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
