# app.py
# Entry point for Member Retention Advisor. It decides which pages exist:
#   - logged out: only the login screen, with no sidebar menu
#   - logged in:  the full menu, starting on the Dashboard
# Run with:  streamlit run app.py

import streamlit as st

from common import setup_database

st.set_page_config(page_title="Member Retention Advisor", page_icon="🏋️")

# Create the database tables (only runs once per server start)
setup_database()

if "username" not in st.session_state:
    # Logged out: the login screen is the only page, and the menu is hidden
    page = st.navigation([st.Page("pages/0_Login.py", title="Login", icon="🔒")], position="hidden")
else:
    pages = [
        # Login stays registered (but hidden from the menu) so Logout can go back to it
        st.Page("pages/0_Login.py", title="Login", icon="🔒", visibility="hidden"),
        st.Page("pages/1_Dashboard.py", title="Dashboard", icon="📊", default=True),
        st.Page("pages/2_Upload_CSVs.py", title="Upload CSVs", icon="📁"),
        st.Page("pages/3_At_Risk_Members.py", title="At-Risk Members", icon="⚠️"),
        st.Page("pages/4_Member_Detail.py", title="Member Detail", icon="👤"),
    ]
    # Only the owner sees Owner Summary in the menu
    if st.session_state["role"] == "Owner":
        pages.append(st.Page("pages/5_Owner_Summary.py", title="Owner Summary", icon="📋"))
    pages += [
        st.Page("pages/6_Members.py", title="All Members", icon="👥"),
        st.Page("pages/7_Settings.py", title="Settings", icon="⚙️"),
        st.Page("pages/8_Help.py", title="Help", icon="❓"),
    ]
    page = st.navigation(pages)

page.run()
