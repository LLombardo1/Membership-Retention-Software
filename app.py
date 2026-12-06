"""
Member Retention Advisor - start here.
Run with:  streamlit run app.py

Logged out, the only page is the login screen.
Logged in, the menu shows every page and opens on the Dashboard.
"""

import streamlit as st

from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor")
setup_database()

if "username" not in st.session_state:
    menu = st.navigation([st.Page("pages/login.py", title="Login")], position="hidden")
else:
    pages = [
        # Still registered (but hidden) so the Logout button can switch back to it
        st.Page("pages/login.py", title="Login", visibility="hidden"),
        st.Page("pages/dashboard.py", title="Dashboard", default=True),
        st.Page("pages/upload.py", title="Upload CSVs"),
        st.Page("pages/at_risk.py", title="At-Risk Members"),
        st.Page("pages/member_detail.py", title="Member Detail"),
    ]
    if st.session_state["role"] == "Owner":
        pages.append(st.Page("pages/owner_summary.py", title="Owner Summary"))
    pages += [
        st.Page("pages/members.py", title="All Members"),
        st.Page("pages/settings.py", title="Settings"),
        st.Page("pages/help.py", title="Help"),
    ]
    menu = st.navigation(pages)

menu.run()
