import streamlit as st
from backend import auth, database, queries
from page_helpers import setup_database

st.set_page_config(page_title="Member Retention Advisor", layout="wide")
if auth.get_db_key() is None:
    st.error("Encryption key missing. Add DB_KEY to Streamlit Secrets (Cloud: app > Settings > Secrets; "
             "locally: .streamlit/secrets.toml).")
    st.code('python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"')
    st.stop()
setup_database()
# A different key would show gibberish as names
try:
    row = database.fetch_one("SELECT name FROM members WHERE name IS NOT NULL LIMIT 1")
    auth.decrypt(row["name"] if row else None)
except RuntimeError:
    st.error("This database was saved with a different DB_KEY. Put the old key back in Secrets, or delete "
             "retention.db and load the data again.")
    st.stop()

if "username" not in st.session_state:
    st.markdown("""
        <style>
        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none;
        }
        </style>
    """, unsafe_allow_html=True)
    st.navigation([st.Page("pages/login.py", title="Login")], position="hidden").run()
    st.stop()

# Each page also checks the role itself
if st.session_state["role"] == "Owner":
    pages = {
        "Overview": [st.Page("pages/dashboard.py", title="Dashboard", default=True)],
        "Member work": [st.Page("pages/follow_ups.py", title="Follow-ups"),
                        st.Page("pages/at_risk.py", title="At-Risk Members"),
                        st.Page("pages/member_detail.py", title="Members")],
        "Data and settings": [st.Page("pages/upload.py", title="Upload CSVs"),
                              st.Page("pages/gym_setup.py", title="Gym Setup")],
        "More": [st.Page("pages/help.py", title="Help")],
    }
else:
    pages = {
        "Overview": [st.Page("pages/dashboard.py", title="Dashboard", default=True)],
        "My work": [st.Page("pages/follow_ups.py", title="My Follow-ups"),
                    st.Page("pages/member_detail.py", title="Members")],
        "More": [st.Page("pages/help.py", title="Help")],
    }
current = st.navigation(pages | {"Account": [st.Page("pages/login.py", title="Login")]}, position="hidden")
with st.sidebar:
    st.title(queries.get_setting("gym_name") or "Member Retention Advisor")
    for section, section_pages in pages.items():
        st.caption(section)
        for page in section_pages:
            st.page_link(page)
current.run()
