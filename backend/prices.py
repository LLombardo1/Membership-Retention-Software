"""Plan prices (used when a member has no price of their own) and revenue at risk."""

import pandas as pd

from backend import csv_import, queries
from backend.csv_reader import find_column, read_file
from backend.database import execute, fetch_one, fetch_value, run_query

MONTHS_AT_RISK = 12  # revenue at risk = monthly price x 12


def get_plan_prices():
    """Every plan members are on (plus any priced plan), with how many members use it."""
    return run_query("""
        SELECT plans.plan, p.monthly_price, COUNT(m.member_id) AS members
        FROM (SELECT plan FROM members WHERE plan IS NOT NULL UNION SELECT plan FROM plan_prices) plans
        LEFT JOIN plan_prices p ON p.plan = plans.plan
        LEFT JOIN members m ON m.plan = plans.plan
        GROUP BY plans.plan
        ORDER BY plans.plan
    """)


def set_plan_price(plan, monthly_price, username):
    """Returns True if the price changed."""
    old = fetch_one("SELECT monthly_price FROM plan_prices WHERE plan = ?", (plan,))
    if old and old["monthly_price"] == monthly_price:
        return False
    execute("""
        INSERT INTO plan_prices (plan, monthly_price, updated_by) VALUES (?, ?, ?)
        ON CONFLICT (plan) DO UPDATE SET monthly_price = excluded.monthly_price,
            updated_by = excluded.updated_by, updated_at = datetime('now', 'localtime')
    """, (plan, monthly_price, username))
    old_text = f"${old['monthly_price']:,.2f}" if old else "no price"
    queries.log_action(username, "changed plan price", f"{plan}: {old_text} -> ${monthly_price:,.2f}")
    refresh_revenue_at_risk()
    return True


def remove_plan_price(plan, username):
    if not fetch_one("SELECT plan FROM plan_prices WHERE plan = ?", (plan,)):
        return False
    execute("DELETE FROM plan_prices WHERE plan = ?", (plan,))
    queries.log_action(username, "removed plan price", plan)
    refresh_revenue_at_risk()
    return True


def save_plan_prices(edited, username, original=None):
    """The Gym Setup table. With original, deleted rows are removed. Blank prices are left alone."""
    changed, removed, problems, seen = 0, 0, [], set()
    for plan, price in zip(edited["plan"], edited["monthly_price"]):
        plan = "" if pd.isna(plan) else str(plan).strip()
        if not plan:
            if pd.notna(price):
                problems.append("A row has a price but no plan name, so it was skipped.")
            continue
        if plan.lower() in seen:
            problems.append(f"{plan} is in the table twice. Only the first one was saved.")
            continue
        seen.add(plan.lower())
        if pd.isna(price):
            continue
        if float(price) < 0:
            problems.append(f"{plan}: the price can't be negative.")
            continue
        changed += set_plan_price(plan, float(price), username)
    if original is not None:
        for plan in original["plan"]:
            if plan.lower() not in seen:
                removed += remove_plan_price(plan, username)
    return {"changed": changed, "removed": removed, "problems": problems}


def refresh_revenue_at_risk():
    """After a price changes, open flags get the new revenue at risk."""
    execute(f"""
        UPDATE flags SET revenue_at_risk = (
            SELECT COALESCE(m.monthly_price, p.monthly_price) * {MONTHS_AT_RISK}
            FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
            WHERE m.member_id = flags.member_id)
        WHERE outcome = 'Open' AND status != 'Dismissed'
    """)


def save_price_table(table, username):
    """table is a price list already read, or a CSV file with Plan and Monthly Price columns."""
    if not isinstance(table, pd.DataFrame):
        table, messages = read_file(table)
        if table is None:
            return {"saved": 0, "problems": [message["text"] for message in messages]}
    plan_column = find_column(table.columns, "plan")
    price_column = find_column(table.columns, "monthly_price")
    if not plan_column or not price_column:
        return {"saved": 0, "problems": ["The file needs a Plan column and a Monthly Price column."]}

    saved, problems = 0, []
    for number, (plan, price) in enumerate(zip(table[plan_column], table[price_column]), start=2):
        amount, problem = csv_import.parse_money(price)
        if not csv_import.clean(plan):
            problems.append(f"Row {number}: the plan name is blank.")
        elif problem or amount is None:
            problems.append(f"Row {number}: the price for {plan} is {problem or 'missing'}.")
        else:
            set_plan_price(csv_import.clean(plan), amount, username)
            saved += 1
    return {"saved": saved, "problems": problems}


def revenue_at_risk(member_id):
    """A year of the member's own price or their plan's price, or None if neither is known."""
    price = fetch_value("""
        SELECT COALESCE(m.monthly_price, p.monthly_price)
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.member_id = ?
    """, (member_id,))
    return None if price is None else price * MONTHS_AT_RISK


def unpriced_plans():
    """Plans members are on where neither the member nor the plan has a price."""
    rows = run_query("""
        SELECT DISTINCT m.plan
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.monthly_price IS NULL AND p.monthly_price IS NULL AND m.plan IS NOT NULL
        ORDER BY m.plan
    """)
    return rows["plan"].tolist()
