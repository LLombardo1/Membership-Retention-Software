# app.py
# Login screen for Member Retention Advisor.
# Run with:  streamlit run app.py

import streamlit as st

import db
from auth import check_login
from common import setup_database, show_sidebar

st.set_page_config(page_title="Member Retention Advisor", page_icon="🏋️")

# Create the database tables (only runs once per server start)
setup_database()

st.title("Member Retention Advisor")
st.write("Spot gym members who are quietly fading out before they cancel.")

# Already logged in -> show a welcome message instead of the form
if "username" in st.session_state:
    show_sidebar()
    st.success(f"Welcome back, {st.session_state['username']}!")
    if st.button("Go to Dashboard"):
        st.switch_page("pages/1_Dashboard.py")
    st.stop()

# Login form - the role comes from the users table, not from a dropdown
with st.form("login_form"):
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    submitted = st.form_submit_button("Log in")

st.caption("Test logins: staff / staff123 (Staff) and owner / owner123 (Owner)")

if submitted:
    username = username.strip()
    if username == "":
        st.error("Please enter a username.")
    else:
        user = check_login(username, password)
        if user is None:
            db.log_action(username, "failed login")
            st.error("Wrong username or password.")
        else:
            db.log_action(user["username"], "logged in")
            st.session_state["username"] = user["username"]
            st.session_state["role"] = user["role"]
            st.switch_page("pages/1_Dashboard.py")
