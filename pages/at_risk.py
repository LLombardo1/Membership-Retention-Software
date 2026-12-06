from contextlib import closing
from datetime import date
import streamlit as st
from backend import actions, auth, flags, queries
from backend.database import get_connection
from flag_cards import assign_box
from page_helpers import (money, open_member, page_header, require_login, run_report_button, show_message,
                          show_report, stat_row)

PER_PAGE = 15

require_login(owner_only=True)
st.session_state["back_to"] = ("pages/at_risk.py", "At-Risk Members")

_, right = page_header("At-Risk Members")
show_message()
run_report_button(right)
show_report()  # Refresh flags before reading the list.

with closing(get_connection()) as conn:
    items = actions.get_open_flags(conn)

severities = [item["severity"] for item in items]
stat_row([("Open Flags", len(items))] + [(level, severities.count(level)) for level in actions.SEVERITIES])

if queries.count_members() == 0:
    st.info("No members yet. Upload CSVs to get started.")
    st.stop()


def flag_label(item):
    return flags.LABELS.get(item["flag_type"], item["flag_type"])


col1, col2, col3, col4 = st.columns(4)
search = col1.text_input("Search name")
severity = col2.selectbox("Severity", ["All"] + actions.SEVERITIES)
flag_type = col3.selectbox("Flag type", ["All"] + sorted({flag_label(item) for item in items}))
staff = col4.selectbox("Assigned staff", ["All", "Not assigned"] + auth.list_staff())

shown = [item for item in items
         if (not search or search.strip().lower() in item["name"].lower())  # Treat search text literally.
         and severity in ("All", item["severity"])
         and flag_type in ("All", flag_label(item))
         and staff in ("All", item["assigned_to"] or "Not assigned")]

if not shown:
    st.info("No open flags match these filters." if items else "No open flags. Nobody is at risk right now.")
    st.stop()


def visit_change(item):
    before, now = item["baseline_visits_per_week"], item["recent_visits_per_week"]
    if before is None:
        return "-", "no visit history"
    change = "down" if now < before else "up" if now > before else "no change"
    return f"{flags.num(before)} → {flags.num(now)}", f"a week ({change})"


def last_visit(item):
    if not item["last_visit"]:
        return "-", "no visits on file"
    day = date.fromisoformat(item["last_visit"][:10])
    days = item["days_since_last_visit"]
    return day.strftime("%b %-d, %Y"), ("" if days is None else f"{days} day{'s' if days != 1 else ''} without a visit")


def member_row(item):
    with st.container(border=True):
        top, assign, button = st.columns([5, 1.4, 1], vertical_alignment="center")
        top.markdown(f"**{item['name']}** &nbsp; :gray-badge[{item['severity']}] &nbsp; :gray[{flag_label(item)}]")
        assign_box(item, f"risk_{item['flag_id']}", assign)
        if button.button("Open", key=f"open_{item['flag_id']}", width="stretch"):
            open_member(item["member_id"])

        revenue = "Unknown" if item["revenue_at_risk"] is None else f"{money(item['revenue_at_risk'])}/yr"
        for column, label, (value, note) in zip(st.columns(4), ["Visits", "Last visit", "Revenue at risk", "Assigned to"],
                                                [visit_change(item), last_visit(item), (revenue, ""),
                                                 (item["assigned_to"] or "Not assigned", item["status"])]):
            column.metric(label, value)
            column.caption(note)

        ai = item["explanation_source"] == "ai" and item["explanation"]
        st.caption(item["explanation"] if ai else (item["reason"] or "No reason recorded."))


pages = (len(shown) - 1) // PER_PAGE + 1
page = 1
if pages > 1:
    left, _ = st.columns([1, 3])
    page = left.selectbox("Page", range(1, pages + 1),
                          format_func=lambda n: f"Page {n} of {pages} ({len(shown)} members)")
else:
    st.caption(f"{len(shown)} member{'s' if len(shown) != 1 else ''}")

for item in shown[(page - 1) * PER_PAGE: page * PER_PAGE]:
    member_row(item)
