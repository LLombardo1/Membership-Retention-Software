"""
Member Retention Advisor - start here.
Run with:  streamlit run app.py

Logged out, the only page is the login screen (pages/login.py). After logging in, the menu only lists
the pages that person's role can use (each page checks the role again too, and draws
"Logged in as ..." and Log out under the menu: see page_helpers.require_login).
"""

import streamlit as st

from backend import auth
from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor", layout="wide")
# Names, barcodes and notes are encrypted with DB_KEY, so nothing works without it
if auth.get_db_key() is None:
    st.error("Encryption key missing: add DB_KEY to secrets")
    st.stop()
setup_database()

# Log out switches to the login page, so it's in every menu (hidden once logged in)
if "username" not in st.session_state:
    st.navigation([st.Page("pages/login.py", title="Login")], position="hidden").run()
    st.stop()

login = st.Page("pages/login.py", title="Login", visibility="hidden")
role = st.session_state["role"]
dashboard = st.Page("pages/dashboard.py", title="Dashboard", default=True)
member_detail = st.Page("pages/member_detail.py", title="Member Detail")
help_page = st.Page("pages/help.py", title="Help")

if role == "Owner":
    menu = st.navigation({
        "Home": [dashboard, login],
        "Members": [st.Page("pages/at_risk.py", title="At-Risk Members"), member_detail],
        "Follow-ups": [st.Page("pages/owner_review.py", title="Owner Review"),
                       st.Page("pages/follow_ups.py", title="All Follow-ups")],
        "Data": [st.Page("pages/upload.py", title="Upload CSVs")],
        "Admin": [st.Page("pages/gym_setup.py", title="Gym Setup"), help_page],
    })
else:
    menu = st.navigation({
        "Home": [dashboard, login],
        "My Work": [st.Page("pages/follow_ups.py", title="My Follow-ups"), member_detail],
        "Help": [help_page],
    })

menu.run()
