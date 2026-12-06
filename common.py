# common.py
# Shared helpers used by every page: database setup, login check, sidebar.

import os

import streamlit as st

import db

# The five statuses a flagged member can be in
STATUSES = ["New", "Confirmed", "Contacted", "Escalated", "Dismissed"]


@st.cache_resource
def _setup_database(db_path):
    """Create the tables once per server start (per database file)."""
    db.init_db()
    return True


def setup_database():
    """Make sure the database exists before a page uses it."""
    path = db.get_db_path()
    # If retention.db was deleted while the app runs, forget the cached setup and redo it
    if not os.path.exists(path):
        _setup_database.clear()
    _setup_database(path)


def money(amount):
    """Format a number as dollars, e.g. 948 -> $948 and 79.5 -> $79.50."""
    amount = amount or 0
    if amount == int(amount):
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def show_empty_state():
    """Friendly message shown when there are no members in the database yet."""
    st.info("No members yet. Upload your weekly CSV files to get started.")
    if st.button("Upload CSVs", key="empty_upload"):
        st.switch_page("pages/2_Upload_CSVs.py")


def show_sidebar():
    """Show who is logged in and a Logout button in the sidebar."""
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state['username']}**")
        st.write(f"Role: {st.session_state['role']}")
        if st.button("Logout"):
            db.log_action(st.session_state["username"], "logged out")
            st.session_state.clear()
            st.switch_page("pages/0_Login.py")  # app.py will now show only the login screen


def require_login(owner_only=False):
    """Stop the page if nobody is logged in (or if it's owner-only and the user isn't the owner)."""
    setup_database()
    if "username" not in st.session_state:
        # Normally app.py never shows a page before login; this is a safety net
        st.warning("Please log in")
        st.stop()
    show_sidebar()
    if owner_only and st.session_state["role"] != "Owner":
        st.error("Only the owner can view this page.")
        db.log_action(st.session_state["username"], "blocked from owner page")
        if st.button("Back to Dashboard", key="blocked_back"):
            st.switch_page("pages/1_Dashboard.py")
        st.stop()
