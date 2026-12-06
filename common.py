# common.py
# Shared helpers and fake data used by every page.
# Nothing here talks to a database yet - it is all hard-coded for the UI demo.

import pandas as pd
import streamlit as st

# The five statuses a flagged member can be in
STATUSES = ["New", "Confirmed", "Contacted", "Escalated", "Dismissed"]

# Fake members so every page has something to show
FAKE_MEMBERS = [
    {"Name": "Maria Lopez", "Status": "New", "Plan": "Premium", "Monthly Fee": 79, "Joined": "2023-02-14",
     "Last Visit": "2026-11-08", "Email": "maria@example.com",
     "Reason": "Went from 4 visits a week to none in the last 3 weeks.", "Revenue at Risk": 948},
    {"Name": "James Carter", "Status": "Confirmed", "Plan": "Basic", "Monthly Fee": 39, "Joined": "2024-06-01",
     "Last Visit": "2026-11-15", "Email": "james@example.com",
     "Reason": "Visits dropped by half over the last month.", "Revenue at Risk": 468},
    {"Name": "Aisha Khan", "Status": "Contacted", "Plan": "Premium", "Monthly Fee": 79, "Joined": "2022-09-20",
     "Last Visit": "2026-11-01", "Email": "aisha@example.com",
     "Reason": "Stopped booking classes after a failed payment.", "Revenue at Risk": 948},
    {"Name": "Tom Nguyen", "Status": "Escalated", "Plan": "Family", "Monthly Fee": 129, "Joined": "2021-01-10",
     "Last Visit": "2026-10-28", "Email": "tom@example.com",
     "Reason": "Family plan with no check-ins from any member in 5 weeks.", "Revenue at Risk": 1548},
    {"Name": "Emily Brooks", "Status": "New", "Plan": "Student", "Monthly Fee": 25, "Joined": "2025-08-30",
     "Last Visit": "2026-11-20", "Email": "emily@example.com",
     "Reason": "Only checks in on weekends now, down from daily visits.", "Revenue at Risk": 300},
    {"Name": "Carlos Diaz", "Status": "Dismissed", "Plan": "Basic", "Monthly Fee": 39, "Joined": "2024-03-12",
     "Last Visit": "2026-11-25", "Email": "carlos@example.com",
     "Reason": "Short drop in visits while traveling for work.", "Revenue at Risk": 468},
]

# Fake visits-per-week numbers (last 8 weeks) for the detail chart
FAKE_VISITS = {
    "Maria Lopez": [4, 4, 3, 4, 2, 0, 0, 0],
    "James Carter": [3, 3, 3, 2, 2, 1, 1, 1],
    "Aisha Khan": [5, 4, 5, 4, 1, 0, 0, 0],
    "Tom Nguyen": [6, 5, 4, 2, 0, 0, 0, 0],
    "Emily Brooks": [6, 6, 5, 4, 3, 2, 2, 2],
    "Carlos Diaz": [3, 3, 3, 0, 0, 3, 3, 3],
}


def members_df():
    """Return the fake members as a pandas DataFrame."""
    return pd.DataFrame(FAKE_MEMBERS)


def get_member(name):
    """Find one fake member by name (returns None if not found)."""
    for m in FAKE_MEMBERS:
        if m["Name"] == name:
            return m
    return None


def show_sidebar():
    """Show who is logged in and a Logout button in the sidebar."""
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state['username']}**")
        st.write(f"Role: {st.session_state['role']}")
        if st.button("Logout"):
            st.session_state.clear()
            st.switch_page("app.py")


def require_login():
    """Stop the page if nobody is logged in, otherwise draw the sidebar."""
    if "username" not in st.session_state:
        st.warning("Please log in")
        if st.button("Go to login"):
            st.switch_page("app.py")
        st.stop()
    show_sidebar()
