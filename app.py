"""
Member Retention Advisor - start here.
Run with:  streamlit run app.py

Logged out, the only page is the login screen.
Logged in, the menu shows every page and opens on the Dashboard.
"""

import streamlit as st

from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor", page_icon="🏋️")
setup_database()

if "username" not in st.session_state:
    menu = st.navigation([st.Page("pages/login.py", title="Login", icon="🔒")], position="hidden")
else:
    pages = [
        # Still registered (but hidden) so the Logout button can switch back to it
        st.Page("pages/login.py", title="Login", icon="🔒", visibility="hidden"),
        st.Page("pages/dashboard.py", title="Dashboard", icon="📊", default=True),
        st.Page("pages/upload.py", title="Upload CSVs", icon="📁"),
        st.Page("pages/at_risk.py", title="At-Risk Members", icon="⚠️"),
        st.Page("pages/member_detail.py", title="Member Detail", icon="👤"),
    ]
    if st.session_state["role"] == "Owner":
        pages.append(st.Page("pages/owner_summary.py", title="Owner Summary", icon="📋"))
    pages += [
        st.Page("pages/members.py", title="All Members", icon="👥"),
        st.Page("pages/settings.py", title="Settings", icon="⚙️"),
        st.Page("pages/help.py", title="Help", icon="❓"),
    ]
    menu = st.navigation(pages)

menu.run()
