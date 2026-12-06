"""Member Retention Advisor. Run with: streamlit run app.py
Logged out, the only page is the login screen. Logged in, the menu lists the pages that role can use."""

import streamlit as st

from backend import auth, queries
from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor", layout="wide")
# Names, barcodes and notes are encrypted with DB_KEY, so nothing works without it
if auth.get_db_key() is None:
    st.error("Encryption key missing: add DB_KEY to secrets")
    st.stop()
setup_database()

if "username" not in st.session_state:
    st.navigation([st.Page("pages/login.py", title="Login")], position="hidden").run()
    st.stop()

# One flat menu per role. Each page also checks the role itself.
if st.session_state["role"] == "Owner":
    pages = [st.Page("pages/dashboard.py", title="Dashboard", default=True),
             st.Page("pages/follow_ups.py", title="Follow-ups"),
             st.Page("pages/at_risk.py", title="At-Risk Members"),
             st.Page("pages/member_detail.py", title="Members"),
             st.Page("pages/upload.py", title="Upload CSVs"),
             st.Page("pages/gym_setup.py", title="Gym Setup"),
             st.Page("pages/help.py", title="Help")]
else:
    pages = [st.Page("pages/dashboard.py", title="Dashboard", default=True),
             st.Page("pages/follow_ups.py", title="My Follow-ups"),
             st.Page("pages/member_detail.py", title="Members"),
             st.Page("pages/help.py", title="Help")]
# The menu is drawn by hand so the gym's name (Gym Setup > Gym) can sit above it as a title
current = st.navigation(pages + [st.Page("pages/login.py", title="Login")], position="hidden")  # login: for Log out
with st.sidebar:
    st.title(queries.get_setting("gym_name") or "Member Retention Advisor")
    for page in pages:
        st.page_link(page)
current.run()
