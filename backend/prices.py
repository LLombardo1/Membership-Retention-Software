"""Save plan prices and calculate revenue at risk."""

import pandas as pd

from backend import csv_import, queries
from backend.csv_reader import find_column, read_file
from backend.database import execute, fetch_one, fetch_value, run_query

MONTHS_AT_RISK = 12


def get_plan_prices():
    """Get plan prices and member counts."""
    return run_query("""
        SELECT plans.plan, p.monthly_price, COUNT(m.member_id) AS members
        FROM (SELECT plan FROM members WHERE plan IS NOT NULL UNION SELECT plan FROM plan_prices) plans
        LEFT JOIN plan_prices p ON p.plan = plans.plan
        LEFT JOIN members m ON m.plan = plans.plan
        GROUP BY plans.plan
        ORDER BY plans.plan
    """)


def set_plan_price(plan, monthly_price, username):
    """Save a plan price and report whether it changed."""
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
    """Save edited plan prices and remove deleted plans."""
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
    """Update open flags after a plan price changes."""
    execute(f"""
        UPDATE flags SET revenue_at_risk = (
            SELECT COALESCE(m.monthly_price, p.monthly_price) * {MONTHS_AT_RISK}
            FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
            WHERE m.member_id = flags.member_id)
        WHERE outcome = 'Open' AND status != 'Dismissed'
    """)


def save_price_table(table, username):
    """Read and save a plan price table or CSV file."""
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
    """Calculate one year of dues, or return None if price is unknown."""
    price = fetch_value("""
        SELECT COALESCE(m.monthly_price, p.monthly_price)
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.member_id = ?
    """, (member_id,))
    return None if price is None else price * MONTHS_AT_RISK


def unpriced_plans():
    """List plans that have no member or plan price."""
    rows = run_query("""
        SELECT DISTINCT m.plan
        FROM members m LEFT JOIN plan_prices p ON p.plan = m.plan
        WHERE m.monthly_price IS NULL AND p.monthly_price IS NULL AND m.plan IS NOT NULL
        ORDER BY m.plan
    """)
    return rows["plan"].tolist()
