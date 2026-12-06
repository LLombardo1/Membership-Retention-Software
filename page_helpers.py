"""Helpers shared by every page: database setup, login check, and the pieces every page is built from."""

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
        if st.button("Go to my Dashboard"):
            st.switch_page("pages/dashboard.py")
        st.stop()


def show_sidebar():
    """Who is logged in, under the menu. Log out clears the session and goes back to the login screen."""
    with st.sidebar:
        st.divider()
        st.caption(f"Logged in as {st.session_state['username']} ({st.session_state['role']})")
        if st.button("Log out", width="stretch"):
            queries.log_action(st.session_state["username"], "logged out")
            st.session_state.clear()
            st.switch_page("pages/login.py")


# ---------- the pieces every page is built from ----------

def page_header(title, breadcrumb="", button=None):
    """Title and grey breadcrumb on the left, at most one main button on the right.
    button is (label, page). Returns the two right-hand columns for a filter or a popover."""
    left, middle, right = st.columns([3, 1.2, 1], vertical_alignment="bottom")
    left.title(title)
    if breadcrumb:
        left.caption(breadcrumb)
    if button and right.button(button[0], type="primary", width="stretch"):
        st.switch_page(button[1])
    return middle, right


def stat_card(label, value, sub=""):
    """A bordered box: small grey label, big number, grey line under it."""
    with st.container(border=True):
        st.metric(label, value)
        st.caption(sub or "&nbsp;")


def stat_row(cards):
    """stat_card()s side by side. cards is a list of (label, value, sub)."""
    for column, card in zip(st.columns(len(cards)), cards):
        with column:
            stat_card(*card)


def empty_state(text):
    """What a list or table shows when there's nothing in it."""
    with st.container(border=True):
        st.caption(text)


def show_message():
    """The message saved before the page reloaded, like "Moved Ana to Contacted"."""
    if "action_message" in st.session_state:
        st.toast(st.session_state.pop("action_message"))


def open_member(member_id):
    st.session_state["member_id"] = member_id
    st.switch_page("pages/member_detail.py")


def money(amount):
    """948 -> '$948', 79.5 -> '$79.50'"""
    amount = amount or 0
    if amount == int(amount):
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"
