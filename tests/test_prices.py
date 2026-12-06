import io

from backend import coverage, prices, queries
from backend.database import execute, fetch_value


def add_member(member_id, plan, price=None):
    execute("INSERT INTO members (member_id, name, plan, monthly_price) VALUES (?, ?, ?, ?)",
            (member_id, f"Member {member_id}", plan, price))


def test_revenue_at_risk_uses_plan_price_when_member_has_none(empty_db):
    add_member("M1", "Basic Monthly")
    add_member("M2", "Basic Monthly", 50)
    add_member("M3", "Corporate Plan")
    prices.set_plan_price("Basic Monthly", 29, "owner")

    assert prices.revenue_at_risk("M1") == 29 * 12
    assert prices.revenue_at_risk("M2") == 50 * 12  # the member's own price wins
    assert prices.revenue_at_risk("M3") is None
    members = queries.get_all_members().set_index("member_id")
    assert members.loc["M1", "monthly_price"] == 29


def test_missing_plans_are_reported(empty_db):
    add_member("M1", "Basic Monthly")
    add_member("M2", "Corporate Plan")
    prices.set_plan_price("Basic Monthly", 29, "owner")
    assert prices.unpriced_plans() == ["Corporate Plan"]
    warnings = coverage.get_coverage()[1]
    assert any("Corporate Plan" in w and "Settings > Plans and prices" in w for w in warnings)


def test_saving_prices_is_logged(empty_db):
    add_member("M1", "Basic Monthly")
    table = prices.get_plan_prices()
    table["monthly_price"] = [29.0]
    assert prices.save_plan_prices(table, "owner")["changed"] == 1
    assert prices.save_plan_prices(table, "owner")["changed"] == 0  # nothing changed the second time
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'changed plan price'") == 1


def test_plan_price_file_reports_bad_rows(empty_db):
    data = b"Plan,Monthly Price\nBasic Monthly,$29.00\nEuro Plan,\"49,00 EUR\"\n,10\nBad Plan,lots\n"
    result = prices.import_plan_price_file(io.BytesIO(data), "owner")
    assert result["saved"] == 2
    assert result["problems"] == ["Row 4: the plan name is blank.",
                                  "Row 5: the price for Bad Plan is not a number."]
    assert fetch_value("SELECT monthly_price FROM plan_prices WHERE plan = 'Euro Plan'") == 49.0


def test_plan_price_file_needs_both_columns(empty_db):
    result = prices.import_plan_price_file(io.BytesIO(b"Plan,Notes\nBasic,hi\n"), "owner")
    assert result["saved"] == 0 and "Monthly Price column" in result["problems"][0]


def test_settings_table_adds_changes_and_removes_plans(empty_db):
    add_member("M1", "Basic Monthly")
    prices.set_plan_price("Old Promo", 10, "owner")
    original = prices.get_plan_prices()
    edited = original[original["plan"] != "Old Promo"].copy()  # the owner deleted Old Promo's row
    edited.loc[edited["plan"] == "Basic Monthly", "monthly_price"] = 29
    edited.loc[len(edited)] = {"plan": "  Premium  ", "monthly_price": 59, "members": None}  # a new plan
    edited.loc[len(edited)] = {"plan": "premium", "monthly_price": 99, "members": None}  # same name twice
    result = prices.save_plan_prices(edited, "owner", original)
    assert (result["changed"], result["removed"]) == (2, 1)
    assert any("twice" in problem for problem in result["problems"])
    table = prices.get_plan_prices().set_index("plan")["monthly_price"].to_dict()
    assert table == {"Basic Monthly": 29, "Premium": 59}
    assert fetch_value("SELECT COUNT(*) FROM audit_log WHERE action = 'removed plan price'") == 1


def test_price_change_updates_open_flags(empty_db):
    add_member("M1", "Basic Monthly")
    execute("INSERT INTO flags (member_id, flag_type, severity) VALUES ('M1', 'gone_silent', 'High')")
    execute("INSERT INTO flags (member_id, flag_type, severity, status) VALUES ('M1', 'gone_silent', 'High', 'Dismissed')")
    prices.set_plan_price("Basic Monthly", 30, "owner")
    assert fetch_value("SELECT revenue_at_risk FROM flags WHERE status = 'New'") == 360
    assert fetch_value("SELECT revenue_at_risk FROM flags WHERE status = 'Dismissed'") is None  # closed: left alone
    prices.remove_plan_price("Basic Monthly", "owner")
    assert fetch_value("SELECT revenue_at_risk FROM flags WHERE status = 'New'") is None  # unknown again
