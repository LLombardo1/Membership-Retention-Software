import streamlit as st

from backend import auth, queries

# Already logged in (like after the Back button): go to the Dashboard
if "username" in st.session_state:
    st.switch_page("pages/dashboard.py")

st.title("Member Retention Advisor")
st.caption("Spot gym members who are quietly fading out before they cancel.")
left, _ = st.columns([1, 1.5])
with left.form("login_form"):
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    submitted = st.form_submit_button("Log in", type="primary")
left.caption("Test logins: staff / staff123 (Staff) and owner / owner123 (Owner)")

if submitted:
    username = username.strip()
    user = auth.check_login(username, password)
    if not username:
        st.error("Please enter a username.")
    elif user is None:
        queries.log_action(username, "failed login")
        st.error("Wrong username or password.")
    else:
        queries.log_action(username, "logged in")
        st.session_state["username"] = user["username"]
        st.session_state["role"] = user["role"]
        st.rerun()  # the menu is built again for their role
