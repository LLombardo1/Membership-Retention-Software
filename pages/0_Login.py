# 0_Login.py
# The login screen. It's the only page people can see until they log in.

import streamlit as st

import db
from auth import check_login

# Already logged in (e.g. right after the login below) -> go to the Dashboard
if "username" in st.session_state:
    st.switch_page("pages/1_Dashboard.py")

st.title("Member Retention Advisor")
st.write("Spot gym members who are quietly fading out before they cancel.")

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
            # Rerun so app.py builds the full menu, then the check above opens the Dashboard
            st.rerun()
