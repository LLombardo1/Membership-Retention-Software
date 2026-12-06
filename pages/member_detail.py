from contextlib import closing

import pandas as pd
import streamlit as st

from backend import actions, flags, patterns, queries
from backend.database import get_connection
from flag_cards import show_card
from page_helpers import empty_state, money, open_member, page_header, require_login, show_message, stat_row

require_login()
username, role = st.session_state["username"], st.session_state["role"]


def show(value, suffix="", empty="-"):
    """None -> '-', so missing data never looks like a zero."""
    return empty if value is None else f"{value}{suffix}"


# ---------- no member picked yet: a search box ----------

def member_search():
    page_header("Members")
    members = queries.get_all_members(assigned_to=None if role == "Owner" else username)
    search = st.text_input("Search name")
    if search:
        members = members[members["name"].str.contains(search.strip(), case=False, regex=False)]
    members = members.reset_index(drop=True)
    if members.empty:
        empty_state("No members match." if search else
                    "No members yet." if role == "Owner" else "No members are assigned to you yet.")
        return
    table = members.assign(last_visit=members["last_visit"].str[:10]).rename(columns={
        "name": "Name", "plan": "Plan", "status": "Status", "last_visit": "Last visit", "at_risk": "Severity"})
    picked = st.dataframe(table[["Name", "Plan", "Status", "Last visit", "Severity"]], hide_index=True,
                          width="stretch", on_select="rerun", selection_mode="single-row", key="member_search_table")
    if picked.selection.rows:
        open_member(members.iloc[picked.selection.rows[0]]["member_id"])


member_id = st.session_state.get("member_id")
member = queries.get_member(member_id) if member_id else None
if member is None:
    member_search()
    st.stop()

with closing(get_connection()) as conn:
    allowed = actions.can_open_member(conn, username, role, member_id)
if not allowed:
    queries.log_action(username, "blocked from member", member_id)
    st.session_state.pop("member_id")
    st.error("You can only open members with a follow-up assigned to you.")
    st.stop()

flag = member["flag"]
with closing(get_connection()) as conn:
    profile = patterns.get_profile(conn, member_id)
    item = actions.get_flag(conn, flag["id"]) if flag else None
    history = actions.get_member_history(conn, member_id)
    notes = actions.get_notes(conn, member_id)

# ---------- header ----------

middle, right = page_header(member["name"])
back_page, back_title = st.session_state.get("back_to", ("pages/dashboard.py", "Dashboard"))
if middle.button(f"Back to {back_title}", width="stretch"):
    st.switch_page(back_page)
if right.button("All members", width="stretch"):
    st.session_state.pop("member_id")
    st.rerun()
show_message()

# Without a join date in the members file, the first check-in is the earliest date we know
joined = "First seen" if profile and profile["join_date_source"] == "first check-in" else "Joined"
join_date = (profile["join_date"] if profile else None) or member["join_date"]
plan = member["plan"] or "No plan"
if role == "Owner":  # staff never see prices
    price = member["monthly_price"] if member["monthly_price"] is not None else member["plan_price"]
    plan += f" ({money(price)}/month)" if price is not None else " (price unknown)"
st.caption(" | ".join([plan, f"{joined} {show(join_date)}", (member["status"] or "Active").capitalize()]))

p = profile or {}
before, now = p.get("baseline_visits_per_week"), p.get("recent_visits_per_week")
usual = " ".join(x for x in [p.get("usual_days"), p.get("usual_time_window")] if x)
cards = [("Last Visit", (member["last_visit"] or "None")[:10]),
         ("Visits/wk", "-" if before is None else f"{flags.num(before)} -> {flags.num(now)}"),
         ("Usual Time", usual or "-"),
         ("Severity", flag["severity"] if flag and flag["severity"] else "Not flagged")]
if role == "Owner":
    revenue = flag["revenue_at_risk"] if flag else None
    cards.append(("Revenue at Risk", "-" if revenue is None else money(revenue)))
stat_row(cards)

# ---------- tabs on the left, notes on the right ----------

left, side = st.columns([3, 1], gap="large")
with left:
    overview, visits_tab, classes_tab, purchases_tab, history_tab = st.tabs(
        ["Overview", "Visits", "Classes", "Purchases", "History"])

with overview:
    if item:
        show_card(item, key="detail_", open_button=False)  # the same card and follow-up form as Follow-ups
    else:
        st.write("Not flagged.")

with visits_tab:
    visits = queries.get_visits(member_id)
    if profile:
        counts = profile["weekly_counts"]
        chart = pd.DataFrame({"Weeks ago": [i - len(counts) + 1 for i in range(len(counts))], "Visits": counts})
        st.line_chart(chart.set_index("Weeks ago"), y_label="Visits per week", height=250)
    if visits.empty:
        empty_state("No visits yet.")
    else:
        st.dataframe(visits, hide_index=True, height=min(400, 38 + 35 * len(visits)))

with classes_tab:
    classes = queries.get_classes(member_id)
    if classes.empty:
        empty_state("No class bookings.")
    else:
        st.dataframe(classes, hide_index=True)

with purchases_tab:
    purchases = queries.get_purchases(member_id)
    if role != "Owner":
        st.write("Only the owner can see purchases.")
    elif purchases.empty:
        empty_state("No purchases.")
    else:
        st.dataframe(purchases, hide_index=True, column_config={"Amount": st.column_config.NumberColumn(format="$%.2f")})

with history_tab:
    if history.empty:
        empty_state("Nothing recorded yet.")
    else:
        st.dataframe(history, hide_index=True, width="stretch")

with side:
    st.subheader("Notes")
    if not notes:
        st.caption("No notes yet.")
    for note in notes:
        st.write(note["note"])
        st.caption(f"{note['username']}, {note['changed_at'][:16]}")
