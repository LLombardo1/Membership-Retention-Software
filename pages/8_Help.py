# 8_Help.py
# Short how-to guide for gym staff and owners.

import streamlit as st
from common import require_login

st.set_page_config(page_title="Help", page_icon="❓")
require_login()

st.title("Help")

st.subheader("How it works")
st.write("1. Upload your check-in and membership CSV files.")
st.write("2. The app flags members whose visits are dropping off.")
st.write("3. Staff review each flag: Confirm, Dismiss, Mark Contacted, or Escalate.")
st.write("4. Owners approve or decline escalated members on the Owner Summary page.")

st.subheader("What the statuses mean")
st.write("- **New**: just flagged, nobody has looked yet")
st.write("- **Confirmed**: staff agree this member is at risk")
st.write("- **Contacted**: staff reached out to the member")
st.write("- **Escalated**: needs an owner decision (e.g. a discount or freeze)")
st.write("- **Dismissed**: false alarm, no action needed")

st.subheader("Which CSV files do I need?")
st.write("- A check-ins file (member name or ID, date of visit)")
st.write("- A memberships file (member, plan, monthly fee, join date)")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/1_Dashboard.py")
if col2.button("Upload CSVs"):
    st.switch_page("pages/2_Upload_CSVs.py")
