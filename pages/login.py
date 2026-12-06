import streamlit as st

from backend import auth, queries

if "username" in st.session_state:
    st.switch_page("pages/dashboard.py")

_, middle, _ = st.columns([1, 1.2, 1])
with middle:
    st.write("")
    st.write("")
    st.header("Member Retention Advisor", text_alignment="center")
    if "reset_notice" in st.session_state:
        st.info(st.session_state.pop("reset_notice"))
    with st.form("login_form"):
        username = st.text_input("Username").strip()
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in", type="primary", width="stretch")
    st.caption("Demo logins: Owner(Demo) / 123 and Staff(Demo) / 123", text_alignment="center")

    if submitted:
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
            st.rerun()
