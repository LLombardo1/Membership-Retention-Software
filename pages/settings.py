import io

import pandas as pd
import streamlit as st

from backend import auth, csv_reader, explain, flags, prices, queries
from backend.csv_columns import TYPE_LABELS
from page_helpers import require_login

require_login(owner_only=True)
username = st.session_state["username"]

st.title("Settings")
if "settings_message" in st.session_state:
    st.success(st.session_state.pop("settings_message"))

plans_tab, staff_tab, gym_tab, rules_tab, mappings_tab = st.tabs(
    ["Plans and prices", "Staff accounts", "Gym", "Flagging rules", "Column mappings"])

with plans_tab:
    st.write("The monthly price of each plan. Members without a price of their own use their plan's price. "
             "Revenue at risk = monthly price x 12. Use 0 for plans that don't renew, like class packs.")
    plans = prices.get_plan_prices()
    price_column = st.column_config.NumberColumn("Monthly price", min_value=0, format="$%.2f")

    st.caption("Click a price to change it. Add a plan in the empty row at the bottom. "
               "Select a row and press Delete to remove a plan's price. Then click Save.")
    # A new key after each save, so the table starts fresh from the database
    version = st.session_state.get("plan_table_version", 0)
    edited = st.data_editor(
        plans,
        hide_index=True,
        width="stretch",
        num_rows="dynamic",
        disabled=["members"],
        column_config={
            "plan": st.column_config.TextColumn("Plan", required=True),
            "monthly_price": price_column,
            "members": "Members on this plan",
        },
        key=f"plan_table_{version}",
    )
    if st.button("Save prices", type="primary"):
        result = prices.save_plan_prices(edited, username, plans)
        for problem in result["problems"]:
            st.warning(problem)
        if not result["problems"]:
            st.session_state["plan_table_version"] = version + 1
            st.session_state["settings_message"] = (f"Saved: {result['changed']} price(s) changed, "
                                                    f"{result['removed']} removed. Open flags were updated.")
            st.rerun()

    with st.expander("Upload a plan price list instead"):
        price_file = st.file_uploader("CSV with Plan and Monthly Price columns", type=["csv"])
        if price_file and st.button("Import plan prices"):
            result = prices.import_plan_price_file(io.BytesIO(price_file.getvalue()), username)
            st.success(f"Saved prices for {result['saved']} plan(s).")
            for problem in result["problems"]:
                st.warning(problem)

with staff_tab:
    st.write("Staff log in to see only the follow-ups you assign them on **Owner Review**. "
             "They can't upload files or see the member list.")
    st.dataframe(auth.list_users(), hide_index=True, width="stretch")
    with st.form("add_staff_form", clear_on_submit=True):
        new_user = st.text_input("New staff username")
        new_password = st.text_input("Password (at least 8 characters)", type="password")
        if st.form_submit_button("Add staff account"):
            error = auth.add_staff(new_user, new_password)
            if error:
                st.error(error)
            else:
                queries.log_action(username, "added staff account", new_user.strip().lower())
                st.session_state["settings_message"] = f"Added staff account {new_user.strip().lower()}."
                st.rerun()

with gym_tab:
    gym_name = queries.get_setting("gym_name")
    with st.form("gym_form"):
        new_name = st.text_input("Gym name", value=gym_name, placeholder="Your gym's name")
        if st.form_submit_button("Save"):
            queries.set_setting("gym_name", new_name.strip(), username)
            st.session_state["settings_message"] = "Gym details saved."
            st.rerun()

with rules_tab:
    st.write("Each member is compared with their own normal: the 8 weeks before the last 3 weeks. "
             "Only active members on a plan that renews are flagged.")
    st.dataframe(pd.DataFrame(flags.RULE_TABLE, columns=["Rule", "Flags a member when"]),
                 hide_index=True, width="stretch")
    st.dataframe(pd.DataFrame(flags.SEVERITY_TABLE, columns=["Severity", "When"]), hide_index=True, width="stretch")
    st.caption("These thresholds are read-only. Changing a rule means re-running the flagging tests and the "
               "answer-key check first (NFR-07).")

    # The owner's switch for Gemini explanations. Off: the template reasons are used.
    ai_on = queries.get_setting("ai_explanations", "off") == "on"
    if st.toggle("Use AI to write explanations (Gemini)", value=ai_on) != ai_on:
        queries.set_setting("ai_explanations", "off" if ai_on else "on", username)
        if ai_on:
            explain.clear_ai_explanations()
        st.rerun()
    key, _ = explain.get_ai_settings()
    st.caption(("AI key found." if key else "No AI key: templates are used.") +
               " Only numbers and signal names are sent. Never names, IDs or contact details.")

    if st.button("Re-run flagging"):
        with st.spinner("Checking members..."):
            result = flags.run_all(username)
        counts = result["counts"]
        st.success(f"{result['message']} Open flags: {counts['High']} high, {counts['Medium']} medium, "
                   f"{counts['Low']} low.")
        if result.get("ai") is not None:
            st.info(explain.summary(result["ai"]))

with mappings_tab:
    mappings = csv_reader.list_mappings()
    if mappings.empty:
        st.write("No saved mappings yet. They're created when you match columns on the Upload CSVs page.")
    else:
        mappings["record_type"] = mappings["record_type"].map(TYPE_LABELS)
        mappings.columns = ["ID", "Type", "File headers", "Saved by", "Saved at"]
        st.dataframe(mappings, hide_index=True, width="stretch")
        mapping_id = st.selectbox("Mapping to delete", mappings["ID"])
        if st.button("Delete mapping"):
            csv_reader.delete_mapping(int(mapping_id), username)
            st.rerun()
