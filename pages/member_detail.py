import json

import pandas as pd
import streamlit as st

from backend import actions, flags, patterns, queries
from backend.database import get_connection
from flag_cards import show_buttons, show_message, show_reason
from page_helpers import BACK_PAGES, money, require_login

require_login(owner_only=True)


def show(value, suffix="", empty="-"):
    """None -> '-', so missing data never looks like a zero."""
    return empty if value is None else f"{value}{suffix}"


def dollars(value):
    return "-" if value is None else money(value)


def percent(value):
    return "-" if value is None else f"{value:.0%}"


st.title("Member Detail")
show_message()

member = queries.get_member(st.session_state.get("selected_member"))
if member is None:
    st.info("No member selected yet. Pick one from the At-Risk Members list.")
    if st.button("Go to At-Risk Members"):
        st.switch_page("pages/at_risk.py")
    st.stop()

conn = get_connection()
profile = patterns.get_profile(conn, member["member_id"])
flag = member["flag"]
item = actions.get_flag(conn, flag["id"]) if flag else None
history = actions.get_member_history(conn, member["member_id"])
conn.close()

st.header(member["name"])
col1, col2, col3 = st.columns(3)
col1.write(f"**Status:** {flag['status'] if flag else 'Not flagged'}")
if flag and flag["severity"]:
    col1.write(f"**Severity:** {flag['severity']}")
if member["monthly_price"] is not None:
    price = f"{money(member['monthly_price'])}/month"
elif member["plan_price"] is not None:
    price = f"{money(member['plan_price'])}/month, from plan prices"
else:
    price = "price unknown"
col2.write(f"**Plan:** {member['plan'] or '-'} ({price})")
col2.write(f"**Last visit:** {member['last_visit'] or 'No visits yet'}")
revenue = flag["revenue_at_risk"] if flag else None
col3.metric("Revenue at risk", money(revenue) if revenue is not None else ("Unknown" if flag else "$0"))

st.subheader("Why this member was flagged")
if item:
    show_reason(item)
else:
    st.write("This member has not been flagged.")

st.subheader("Member profile")
if profile is None:
    st.info("No profile yet. Profiles are built after each upload.")
else:
    # Without a join date in the members file, the first check-in is the earliest date we know
    joined_label = "First seen" if profile["join_date_source"] == "first check-in" else "Joined"
    col1, col2, col3 = st.columns(3)
    col1.markdown(
        f"**Usual days:** {show(profile['usual_days'])}  \n"
        f"**Usual time:** {show(profile['usual_time_window'])}  \n"
        f"**On their usual time:** {percent(profile['time_consistency'])} of visits  \n"
        f"**Visits/week:** {show(profile['baseline_visits_per_week'])} before, "
        f"{show(profile['recent_visits_per_week'])} in the last 3 weeks  \n"
        f"**Trend (last 6 weeks):** {show(profile['trend'])}")
    col2.markdown(
        f"**Favorite class:** {show(profile['favorite_class'])}  \n"
        f"**Regular class:** {show(profile['regular_class'])}  \n"
        f"**Class attendance rate:** {percent(profile['attendance_rate'])}  \n"
        f"**Top purchase:** {show(profile['top_purchase_category'])}  \n"
        f"**Spend/month:** {dollars(profile['spend_baseline_per_month'])} before, "
        f"{dollars(profile['spend_recent_per_month'])} recently")
    col3.markdown(
        f"**{joined_label}:** {show(profile['join_date'])}  \n"
        f"**Member for:** {show(profile['tenure_days'], ' days')}  \n"
        f"**Days since last visit:** {show(profile['days_since_last_visit'])}  \n"
        f"**Longest gap before:** {show(profile['longest_gap_days'], ' days')}  \n"
        f"**Declined payments (30 days):** {show(profile['declined_payments_30d'])}")
    st.caption(f"Based on data up to {profile['as_of']}. '-' means that data wasn't uploaded or the member "
               "is too new to have a baseline.")

    st.subheader("Visits per week")
    counts = profile["weekly_counts"]
    chart = pd.DataFrame({"Weeks ago": [i - len(counts) + 1 for i in range(len(counts))], "Visits": counts})
    if profile["baseline_visits_per_week"] is not None:
        chart["Baseline"] = profile["baseline_visits_per_week"]
    st.line_chart(chart.set_index("Weeks ago"), x_label="Weeks before the latest check-in (0 = last week)",
                  y_label="Visits")
    st.caption("The first 8 weeks are the baseline, the last 3 are compared with it.")

if flag and flag["flag_evidence"]:
    with st.expander("Flag evidence (the numbers each rule used)"):
        evidence = json.loads(flag["flag_evidence"])
        for rule, numbers in evidence.items():
            st.write(f"**{flags.LABELS.get(rule, rule)}**")
            st.json(numbers)

st.subheader("Follow-up")
st.caption("The app never contacts members. Call or talk to them yourself, then record what happened here.")
if item:
    st.write(f"**In:** {actions.tab_of(item['status'], item['outcome'])}")
    show_buttons(item, "detail_", profile_button=False)
else:
    st.write("Nothing to follow up: this member has not been flagged.")

st.subheader("Follow-up history")
if history.empty:
    st.info("Nothing recorded yet.")
else:
    st.dataframe(history, hide_index=True, width="stretch")

st.divider()
back = st.session_state.get("back_to", "pages/at_risk.py")
if st.button(f"Back to {BACK_PAGES[back]}"):
    st.switch_page(back)
