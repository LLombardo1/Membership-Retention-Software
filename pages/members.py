import streamlit as st

from backend import queries
from page_helpers import require_login, show_empty_state

require_login()

st.title("All Members")

if queries.count_members() == 0:
    show_empty_state()
else:
    search = st.text_input("Search by name")
    members = queries.get_all_members(search)

    if members.empty:
        st.info("No members match your search.")
    else:
        table = members.rename(columns={"name": "Name", "plan": "Plan", "monthly_price": "Monthly Fee",
                                        "join_date": "Joined", "last_visit": "Last Visit", "status": "Status"})
        st.dataframe(table[["Name", "Plan", "Monthly Fee", "Joined", "Last Visit", "Status"]],
                     hide_index=True, width="stretch")

        names = dict(zip(members["member_id"], members["name"]))
        member_id = st.selectbox("Choose a member", list(names), format_func=names.get)
        if st.button("Open member"):
            st.session_state["selected_member"] = member_id
            st.switch_page("pages/member_detail.py")

st.divider()
col1, col2 = st.columns(2)
if col1.button("Back to Dashboard"):
    st.switch_page("pages/dashboard.py")
if col2.button("Add member"):
    st.info("Coming soon")
