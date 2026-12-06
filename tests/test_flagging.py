"""The flag rules, severity, merging and outcomes (backend/flags.py), and a full run on the ClubReady files."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from backend import csv_import, csv_reader, explain, flags, prices
from backend.database import execute, fetch_one, fetch_value, get_connection
from gym_builder import (DECLINING, STEADY, add_anchor, add_checkin, add_class, add_declined, add_member,
                         add_purchase, add_weeks, build)

TESTS = Path(__file__).parent
CLUBREADY = Path(__file__).parent / "test_files" / "01_clubready"


def make_profile(**changes):
    """A steady, healthy 3-visits-a-week member. Tests change only the numbers they care about."""
    profile = {
        "member_id": "M1", "as_of": "2026-11-30", "status": "active", "is_recurring": 1,
        "baseline_visits_per_week": 3.0, "recent_visits_per_week": 3.0, "weekly_counts": [3] * 11,
        "days_since_last_visit": 1, "tenure_days": 300, "visits_first_14_days": 4,
        "join_date": "2026-01-01", "join_date_source": "members file",
        "usual_days": "Mon, Wed, Fri", "usual_time_window": "6-8 AM", "time_consistency": 0.9,
        "recent_usual_day_hits": 9, "usual_day_hits_before": 9.0, "recent_off_hours_share": 0.0,
        "classes_attended_baseline": 8, "regular_class": "Spin", "attended_regular_class_recent": 3,
        "no_shows_recent": 0, "late_cancels_recent": 0,
        "purchases_baseline": 6, "recurring_purchase": "Protein Shake", "last_purchase_date": "2026-11-28",
        "spend_baseline_per_month": 30.0, "spend_recent_per_month": 30.0,
        "declined_payments_30d": 0,
    }
    profile.update(changes)
    return profile


def fires(rule, **changes):
    return flags.RULES[rule](make_profile(**changes)) is not None


# ---------- one test per rule: a case that fires, and one just under the threshold ----------

def test_healthy_member_fires_nothing():
    assert flags.find_signals(make_profile()) == {}


def test_rule_declining_regular():
    assert fires("declining_regular", recent_visits_per_week=1.5)          # exactly 50%, drop 1.5
    assert not fires("declining_regular", recent_visits_per_week=1.6)      # just over 50%
    assert not fires("declining_regular", baseline_visits_per_week=1.5, recent_visits_per_week=0.75)  # drop < 1
    assert not fires("declining_regular", baseline_visits_per_week=0.9, recent_visits_per_week=0)    # not a regular


def test_rule_gone_silent():
    assert fires("gone_silent", days_since_last_visit=14)
    assert not fires("gone_silent", days_since_last_visit=13)
    assert fires("gone_silent", baseline_visits_per_week=1.5, days_since_last_visit=21)
    assert not fires("gone_silent", baseline_visits_per_week=1.5, days_since_last_visit=20)


def test_rule_steady_slide():
    assert fires("steady_slide", weekly_counts=[3] * 7 + [4, 3, 2, 1], recent_visits_per_week=2.0)
    assert not fires("steady_slide", weekly_counts=[3] * 7 + [4, 3, 3, 1], recent_visits_per_week=2.3)  # not every week
    assert not fires("steady_slide", weekly_counts=[3] * 7 + [6, 5, 4, 3], recent_visits_per_week=4.0)  # still at baseline
    # Rule 1 already covers a big drop, so rule 3 stays quiet
    assert not fires("steady_slide", weekly_counts=[3] * 7 + [3, 2, 1, 0], recent_visits_per_week=1.0)


def test_rule_routine_break():
    assert fires("routine_break", recent_usual_day_hits=1)
    assert not fires("routine_break", recent_usual_day_hits=2)
    assert not fires("routine_break", recent_usual_day_hits=0, time_consistency=0.59)
    assert not fires("routine_break", recent_usual_day_hits=0, usual_day_hits_before=2.5)  # never came that often
    assert fires("routine_break", recent_off_hours_share=0.67)
    assert not fires("routine_break", recent_off_hours_share=0.5)


def test_rule_new_no_routine():
    assert fires("new_no_routine", tenure_days=20, visits_first_14_days=1)
    assert not fires("new_no_routine", tenure_days=20, visits_first_14_days=2)
    assert not fires("new_no_routine", tenure_days=13, visits_first_14_days=0)
    assert not fires("new_no_routine", tenure_days=43, visits_first_14_days=0)


def test_rule_class_dropoff():
    assert fires("class_dropoff", attended_regular_class_recent=0)
    assert not fires("class_dropoff", attended_regular_class_recent=1)
    assert fires("class_dropoff", no_shows_recent=1, late_cancels_recent=1)
    assert not fires("class_dropoff", no_shows_recent=1)
    assert not fires("class_dropoff", classes_attended_baseline=None, attended_regular_class_recent=0)  # no class file


def test_rule_spending_stop():
    assert fires("spending_stop", last_purchase_date="2026-11-02")             # 28 days ago
    assert not fires("spending_stop", last_purchase_date="2026-11-03")         # 27 days ago
    assert fires("spending_stop", recurring_purchase=None, spend_recent_per_month=15.0)
    assert not fires("spending_stop", recurring_purchase=None, spend_recent_per_month=15.1)
    assert not fires("spending_stop", recurring_purchase=None, spend_recent_per_month=0, purchases_baseline=2)
    assert not fires("spending_stop", purchases_baseline=None, last_purchase_date="2026-01-01")  # no payment file


def test_rule_payment_problem():
    assert fires("payment_problem", declined_payments_30d=1)
    assert not fires("payment_problem", declined_payments_30d=0)
    assert not fires("payment_problem", declined_payments_30d=None)


# ---------- severity and reasons ----------

def test_combine_severity():
    assert flags.combine_severity(["gone_silent"]) == "High"
    assert flags.combine_severity(["declining_regular", "class_dropoff"]) == "High"
    assert flags.combine_severity(["payment_problem", "routine_break"]) == "High"
    assert flags.combine_severity(["declining_regular"]) == "Medium"
    assert flags.combine_severity(["new_no_routine"]) == "Medium"
    assert flags.combine_severity(["class_dropoff", "spending_stop"]) == "Medium"
    assert flags.combine_severity(["payment_problem", "class_dropoff"]) == "Medium"
    assert flags.combine_severity(["spending_stop"]) == "Low"
    assert flags.combine_severity([]) is None


def test_reason_uses_the_real_numbers():
    profile = make_profile(recent_visits_per_week=1.0, recent_usual_day_hits=0, attended_regular_class_recent=0)
    found = flags.find_signals(profile)
    assert list(found) == ["declining_regular", "routine_break", "class_dropoff"]
    reason = " ".join(signal["text"] for signal in found.values())
    assert reason.startswith("Went from about 3 to 1 visit a week.")  # "1 visit", never "visit(s)"
    assert "Usually comes Mon/Wed/Fri 6-8 AM but didn't come on any of those days in the last 3 weeks" in reason
    assert "Stopped attending Spin." in reason


def test_plurals_in_reasons():
    assert flags.visits(1) == "1 visit" and flags.visits(0) == "0 visits" and flags.visits(2.5) == "2.5 visits"
    one = flags.rule_routine_break(make_profile(recent_usual_day_hits=1))[0]
    assert "came on only 1 of those days" in one
    assert flags.rule_payment_problem(make_profile(declined_payments_30d=1))[0].startswith("1 declined payment in")
    assert flags.rule_payment_problem(make_profile(declined_payments_30d=2))[0].startswith("2 declined payments in")
    new = flags.rule_new_no_routine(make_profile(tenure_days=20, visits_first_14_days=1, baseline_visits_per_week=None))
    assert "with only 1 visit in their first 14 days" in new[0]


# ---------- whole runs on a tiny gym ----------

def run(username="owner"):
    conn = build()
    result = flags.run_flagging(conn, username)
    conn.close()
    return result


def open_flag(member_id):
    return fetch_one("SELECT * FROM flags WHERE member_id = ? AND outcome = 'Open' AND status != 'Dismissed'",
                     (member_id,))


def test_flags_a_declining_member_and_logs_the_run(empty_db):
    add_anchor()
    add_member("OK")
    add_weeks("OK", STEADY)
    add_member("DOWN", price=59)
    add_weeks("DOWN", DECLINING)
    result = run()
    assert (result["new"], result["updated"]) == (1, 0)
    flag = open_flag("DOWN")
    assert flag["flag_type"] == "declining_regular" and flag["severity"] == "Medium"
    assert flag["revenue_at_risk"] == 59 * 12
    assert (flag["status"], flag["outcome"], flag["explanation_source"]) == ("New", "Open", "template")
    assert json.loads(flag["flag_evidence"])["declining_regular"]["baseline"] == 3.0
    assert open_flag("OK") is None
    assert fetch_value("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1") == "Flagging run: 1 new, 0 updated"


def test_no_duplicates_when_run_twice(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    assert (run()["new"], run()["updated"]) == (0, 0)
    assert fetch_value("SELECT COUNT(*) FROM flags") == 1


def test_new_signal_is_merged_into_the_open_flag(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    add_declined("DOWN", 2)  # a declined payment shows up in the next upload
    result = run()
    assert (result["new"], result["updated"]) == (0, 1)
    flag = open_flag("DOWN")
    assert json.loads(flag["signals"]) == ["declining_regular", "payment_problem"]
    assert flag["severity"] == "High"
    assert fetch_value("SELECT COUNT(*) FROM flags") == 1


def test_unknown_price_means_unknown_revenue(empty_db):
    add_anchor()
    add_member("DOWN", plan="Mystery Plan", price=None)
    add_weeks("DOWN", DECLINING)
    run()
    assert open_flag("DOWN")["revenue_at_risk"] is None


def test_class_packs_and_inactive_members_are_never_flagged(empty_db):
    add_anchor()
    add_member("PACK", plan="10 Class Pack", price=0)
    add_member("GONE", status="inactive")
    add_member("CLASSPACK", plan="10 Class Pack", price=None)
    for member_id in ["PACK", "GONE", "CLASSPACK"]:
        add_weeks(member_id, DECLINING)
    run()
    assert fetch_value("SELECT COUNT(*) FROM flags") == 0


def test_dismissed_member_waits_28_days_unless_high(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    execute("UPDATE flags SET status = 'Dismissed'")
    assert run()["new"] == 0  # still Medium, inside the cooldown

    execute("UPDATE flags SET updated_at = datetime('now', 'localtime', '-29 days')")
    assert run()["new"] == 1  # cooldown over


def test_high_signal_breaks_the_cooldown(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    execute("UPDATE flags SET status = 'Dismissed'")
    add_declined("DOWN", 2)  # declining + payment problem = High
    assert run()["new"] == 1
    assert open_flag("DOWN")["severity"] == "High"


def test_re_engaged_outcome(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    # They come back: 3 visits in each of the last 2 weeks
    execute("DELETE FROM checkins WHERE member_id = 'DOWN'")
    add_weeks("DOWN", [3] * 8 + [1, 3, 3])
    result = run()
    assert result["outcomes"]["Re-engaged"] == 1
    assert fetch_value("SELECT outcome FROM flags WHERE member_id = 'DOWN'") == "Re-engaged"
    assert result["new"] == 0
    # The Done tab can show who closed it
    assert fetch_value("SELECT note FROM flag_history WHERE outcome = 'Re-engaged'") == "Closed by the flagging run"


def test_canceled_outcome(empty_db):
    add_anchor()
    add_member("DOWN")
    add_weeks("DOWN", DECLINING)
    run()
    execute("UPDATE members SET status = 'canceled' WHERE member_id = 'DOWN'")
    assert run()["outcomes"]["Canceled"] == 1
    assert fetch_value("SELECT outcome FROM flags WHERE member_id = 'DOWN'") == "Canceled"


def test_visit_rules_are_skipped_without_11_weeks(empty_db):
    add_anchor(weeks=10)
    add_member("DOWN")
    add_weeks("DOWN", [0] + [3] * 6 + [1, 1, 0, 0])
    add_member("NEW")
    add_checkin("NEW", 20)
    result = run()
    assert "need 11 weeks of check-ins, have 10" in result["message"]
    assert open_flag("DOWN") is None
    assert open_flag("NEW")["flag_type"] == "new_no_routine"  # not a visit-trend rule, so it still runs


def test_whole_profile_to_flag_with_classes_and_purchases(empty_db):
    add_anchor()
    add_member("M1")
    add_weeks("M1", STEADY)
    for days_ago in [31, 38, 45, 52, 59]:
        add_class("M1", "Spin", days_ago)
        add_purchase("M1", "Protein Shake", 7, days_ago)
    run()
    flag = open_flag("M1")
    assert json.loads(flag["signals"]) == ["class_dropoff", "spending_stop"]
    assert flag["severity"] == "Medium"
    # The template is 2 sentences: the main signal's sentence, then why to check in
    assert flag["reason"] == ("Stopped attending Spin. Skipping a class they loved can be an early sign, "
                              "so say hello soon.")
    assert "Used to buy Protein Shake regularly, nothing in 31 days." in flag["flag_evidence"]  # still recorded


# ---------- a full run on the fake ClubReady files in tests/test_files/01_clubready ----------

def import_folder(folder, by_month=True):
    """Upload plan_prices.csv, then each month's files together, like an owner would."""
    if (folder / "plan_prices.csv").exists():
        with open(folder / "plan_prices.csv", "rb") as file:
            prices.import_plan_price_file(file, "owner")
    batches = sorted(d for d in folder.iterdir() if d.is_dir()) if by_month else [folder]
    for batch in batches:
        files = []
        for path in sorted(batch.glob("*.csv")):
            if path.name != "plan_prices.csv":
                with open(path, "rb") as file:
                    files.append(csv_reader.prepare_file(path.name, file))
        csv_import.import_files(files, "owner")


def test_clubready_run(empty_db, tmp_path):
    """No answer key: the app reads the files, finds who is drifting away on its own, and we check it's sensible."""
    if not (CLUBREADY / "2026-11" / "checkin_export.csv").exists():
        subprocess.run([sys.executable, str(TESTS / "make_clubready.py")], check=True, capture_output=True)

    import_folder(CLUBREADY)
    result = flags.run_all("owner")
    conn = get_connection()
    rows = conn.execute("SELECT member_id, signals, reason FROM flags WHERE outcome = 'Open'").fetchall()
    flagged = {row["member_id"]: json.loads(row["signals"]) for row in rows}
    # Every template reason has the same shape as the AI's: 2 sentences, what changed + why check in
    for row in rows:
        assert len(explain.split_sentences(row["reason"])) == 2, row["reason"]
    eligible = fetch_value("SELECT COUNT(*) FROM member_profiles "
                           "WHERE (status IS NULL OR status = 'active') AND is_recurring != 0")
    conn.close()

    found = {rule: sum(rule in signals for signals in flagged.values()) for rule in flags.RULES}
    timing = time_load_test()
    # docs/validation_results.md is only rewritten on purpose: WRITE_VALIDATION=1 python -m pytest
    folder = Path(__file__).parent.parent / "docs" if os.environ.get("WRITE_VALIDATION") == "1" else tmp_path
    write_validation_results(folder, found, len(flagged), eligible, result, timing)
    assert (folder / "validation_results.md").exists()

    # Every kind of problem shows up in this data (except a slow slide), so those rules should find someone
    for rule, count in found.items():
        if rule != "steady_slide":
            assert count > 0, f"{rule} found nobody"
    # ...but it shouldn't flag most of the gym either
    assert len(flagged) / eligible <= 0.5, f"flagged {len(flagged)} of {eligible} members"


def time_load_test():
    """Import the 2,000-member files into a second database and time one flagging run."""
    sys.path.insert(0, str(TESTS))
    import make_clubready
    import os
    import tempfile
    from backend import auth, database

    folder = Path(tempfile.mkdtemp())
    make_clubready.load_test_members(folder)
    old_db = os.environ["RETENTION_DB"]
    os.environ["RETENTION_DB"] = str(folder / "load.db")
    try:
        database.create_tables()
        auth.create_default_users()
        with open(CLUBREADY / "plan_prices.csv", "rb") as file:
            prices.import_plan_price_file(file, "owner")
        import_folder(folder, by_month=False)
        start = time.time()
        result = flags.run_all("owner")
        seconds = time.time() - start
        members = fetch_value("SELECT COUNT(*) FROM members")
        checkins = fetch_value("SELECT COUNT(*) FROM checkins")
    finally:
        os.environ["RETENTION_DB"] = old_db
    return {"seconds": seconds, "members": members, "checkins": checkins, "flags": sum(result["counts"].values())}


def write_validation_results(folder, found, flagged_count, eligible, result, timing):
    lines = [
        "# Flagging validation results",
        "",
        f"Written by `tests/test_flagging.py::test_clubready_run` on {datetime.now():%Y-%m-%d %H:%M}.",
        "Data: `tests/test_files/01_clubready` (350 members, Aug 25 - Nov 30 2026), uploaded month by month.",
        "There is no answer key: these are the members the app found on its own.",
        "",
        "## What the app found",
        "",
        "| Signal | Members |",
        "|--------|---------|",
    ]
    for rule, count in found.items():
        lines.append(f"| {flags.LABELS.get(rule, rule)} | {count} |")
    lines += [
        "",
        f"Flagged: **{flagged_count}** of {eligible} active members on a renewing plan "
        f"({flagged_count / eligible:.0%}). A member can have more than one signal.",
        "",
        f"Open flags after the run: {result['counts']['High']} high, {result['counts']['Medium']} medium, "
        f"{result['counts']['Low']} low.",
        "",
        "## Speed",
        "",
        f"Building profiles and flagging {timing['members']:,} members ({timing['checkins']:,} check-ins): "
        f"**{timing['seconds']:.2f} seconds** ({timing['flags']} flags).",
        "",
    ]
    folder.mkdir(exist_ok=True)
    (folder / "validation_results.md").write_text("\n".join(lines), encoding="utf-8")
