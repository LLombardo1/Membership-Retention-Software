# 4_Member_Detail.py
# Details for one member plus the actions staff can take.

import pandas as pd
import streamlit as st
from common import require_login, get_member, FAKE_VISITS

st.set_page_config(page_title="Member Detail", page_icon="👤")
require_login()

st.title("Member Detail")

# Make sure a member was picked on the At-Risk page first
name = st.session_state.get("selected_member")
member = get_member(name)
if member is None:
    st.info("No member selected yet. Pick one from the At-Risk Members list.")
    if st.button("Go to At-Risk Members"):
        st.switch_page("pages/3_At_Risk_Members.py")
    st.stop()

st.header(member["Name"])

# Basic info in two columns
col1, col2 = st.columns(2)
col1.write(f"**Status:** {member['Status']}")
col1.write(f"**Plan:** {member['Plan']} (${member['Monthly Fee']}/month)")
col1.write(f"**Email:** {member['Email']}")
col2.write(f"**Joined:** {member['Joined']}")
col2.write(f"**Last visit:** {member['Last Visit']}")
col2.metric("Revenue at risk", f"${member['Revenue at Risk']:,}")

# Fake visits-per-week chart for the last 8 weeks
st.subheader("Visits per week")
weeks = [f"Week {i}" for i in range(1, 9)]
chart_data = pd.DataFrame({"Visits": FAKE_VISITS[member["Name"]]}, index=weeks)
st.line_chart(chart_data)

st.subheader("Why this member was flagged")
st.write(member["Reason"])

# Action buttons (not wired up yet)
st.subheader("Actions")
a1, a2, a3, a4 = st.columns(4)
if a1.button("Confirm", width="stretch"):
    st.info("Coming soon")
if a2.button("Dismiss", width="stretch"):
    st.info("Coming soon")
if a3.button("Mark Contacted", width="stretch"):
    st.info("Coming soon")
if a4.button("Escalate", width="stretch"):
    st.info("Coming soon")

st.divider()
if st.button("Back to list"):
    st.switch_page("pages/3_At_Risk_Members.py")
