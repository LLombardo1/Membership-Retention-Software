"""
Member Retention Advisor - start here.
Run with:  streamlit run app.py

Logged out, the only page is the login screen.
Staff see only their follow-up list and Help. The owner sees every page, in groups.
"""

import streamlit as st

from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor", layout="wide")
setup_database()

# Hidden from the menu: Logout switches to Login, and Member Detail opens from a list
login = st.Page("pages/login.py", title="Login", visibility="hidden")
help_page = st.Page("pages/help.py", title="Help")

if "username" not in st.session_state:
    menu = st.navigation([st.Page("pages/login.py", title="Login")], position="hidden")
elif st.session_state["role"] != "Owner":
    menu = st.navigation([st.Page("pages/my_followups.py", title="My Follow-ups", default=True), help_page, login])
else:
    menu = st.navigation({
        "Home": [st.Page("pages/dashboard.py", title="Dashboard", default=True),
                 st.Page("pages/owner_review.py", title="Owner Review"), login],
        "Members": [st.Page("pages/at_risk.py", title="At-Risk Members"),
                    st.Page("pages/members.py", title="All Members"),
                    st.Page("pages/member_detail.py", title="Member Detail", visibility="hidden")],
        "Data": [st.Page("pages/upload.py", title="Upload CSVs")],
        "Admin": [st.Page("pages/owner_summary.py", title="Owner Summary"),
                  st.Page("pages/settings.py", title="Settings"), help_page],
    })

menu.run()
