"""Helpers shared by every page: database setup, login check, sidebar."""

import os

import streamlit as st

from backend import auth, database, queries

@st.cache_resource
def _create_database(db_path):
    database.create_tables()
    auth.create_default_users()


def setup_database():
    """Create the tables once per server start, or again if the file was deleted."""
    path = database.get_db_path()
    if not os.path.exists(path):
        _create_database.clear()
    _create_database(path)


def home_page():
    """Staff start on their follow-up list, the owner on the Dashboard."""
    return "pages/dashboard.py" if st.session_state.get("role") == "Owner" else "pages/my_followups.py"


def require_login(owner_only=False):
    """Stop the page unless someone is logged in (and is the owner, for owner-only pages)."""
    setup_database()
    if "username" not in st.session_state:
        st.warning("Please log in")
        st.stop()

    show_sidebar()

    if owner_only and st.session_state["role"] != "Owner":
        st.error("Only the owner can view this page.")
        queries.log_action(st.session_state["username"], "blocked from owner page")
        if st.button("Go to my page"):
            st.switch_page(home_page())
        st.stop()


def show_sidebar():
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state['username']}**")
        st.write(f"Role: {st.session_state['role']}")
        if st.button("Logout"):
            queries.log_action(st.session_state["username"], "logged out")
            st.session_state.clear()
            st.switch_page("pages/login.py")


def show_empty_state():
    st.info("No members yet. Upload your weekly CSV files to get started.")
    if st.button("Upload CSVs", key="empty_state_upload"):
        st.switch_page("pages/upload.py")


# Where Member Detail's Back button goes, set by the page the member was opened from
BACK_PAGES = {"pages/at_risk.py": "At-Risk Members", "pages/members.py": "All Members",
              "pages/owner_review.py": "Owner Review"}


def open_member(member_id):
    st.session_state["selected_member"] = member_id
    st.switch_page("pages/member_detail.py")


def money(amount):
    """948 -> '$948', 79.5 -> '$79.50'"""
    amount = amount or 0
    if amount == int(amount):
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"
