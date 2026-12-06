# app.py
# Login screen for Member Retention Advisor.
# Run with:  streamlit run app.py

import streamlit as st
from common import show_sidebar

st.set_page_config(page_title="Member Retention Advisor", page_icon="🏋️")

st.title("Member Retention Advisor")
st.write("Spot gym members who are quietly fading out before they cancel.")

# Already logged in -> show a welcome message instead of the form
if "username" in st.session_state:
    show_sidebar()
    st.success(f"Welcome back, {st.session_state['username']}!")
    if st.button("Go to Dashboard"):
        st.switch_page("pages/1_Dashboard.py")
    st.stop()

# Login form (no real password check yet)
with st.form("login_form"):
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    role = st.selectbox("Role", ["Staff", "Owner"])
    submitted = st.form_submit_button("Log in")

if submitted:
    if username.strip() == "":
        st.error("Please enter a username.")
    else:
        # TODO: check the password against the database later
        st.session_state["username"] = username.strip()
        st.session_state["role"] = role
        st.switch_page("pages/1_Dashboard.py")

st.info("Demo mode: any username and password will work for now.")
