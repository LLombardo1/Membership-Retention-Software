"""
C4 Flag Detector + Ranker: compares each member's recent weeks with their own profile
(backend/patterns.py) and keeps one open flag per member, with a severity and a plain-English reason.

Each rule returns None, or (a sentence using the real numbers, the numbers it used).
Its docstring is the plain-English rule shown on the Settings page.
"""

import json
from datetime import datetime, timedelta

import pandas as pd

from backend import patterns, prices, queries
from backend.database import get_connection


def num(value):
    """3.5 -> '3.5', 3.0 -> '3'"""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def regular(p):
    return p["baseline_visits_per_week"] is not None and p["baseline_visits_per_week"] >= 1


def rule_gone_silent(p):
    """Baseline at least 1 visit/week and no visit for 14 days (21 days if the baseline is under 2/week)."""
    days = p["days_since_last_visit"]
    if regular(p) and days is not None and days >= (14 if p["baseline_visits_per_week"] >= 2 else 21):
        return (f"Hasn't visited in {days} days (usually about {num(p['baseline_visits_per_week'])} visits a week).",
                {"days_since_last_visit": days, "baseline": p["baseline_visits_per_week"]})


def rule_declining_regular(p):
    """Baseline at least 1 visit/week, last 3 weeks at or below 50% of it, and at least 1 visit/week fewer."""
    before, now = p["baseline_visits_per_week"], p["recent_visits_per_week"]
    if regular(p) and now <= 0.5 * before and before - now >= 1:
        return f"Went from about {num(before)} to {num(now)} visits a week.", {"baseline": before, "recent": now}


def rule_new_no_routine(p):
    """Joined 14 days to 6 weeks ago, with fewer than 2 visits in their first 14 days."""
    tenure = p["tenure_days"]
    known = p["join_date_source"] in ("members file", "first check-in")
    if known and tenure is not None and 14 <= tenure <= 42 and p["visits_first_14_days"] < 2:
        word = "joined" if p["join_date_source"] == "members file" else "first visited"
        return (f"New member ({word} {tenure} days ago) with only {p['visits_first_14_days']} visit(s) in their "
                "first 14 days.", {"tenure_days": tenure, "visits_first_14_days": p["visits_first_14_days"]})


def rule_steady_slide(p):
    """Weekly visits fell 3 weeks in a row and last week was at or below 70% of the baseline (if rule 1 didn't fire)."""
    last = p["weekly_counts"][-4:]
    if (p["baseline_visits_per_week"] and not rule_declining_regular(p) and last[0] > last[1] > last[2] > last[3]
            and last[3] <= 0.7 * p["baseline_visits_per_week"]):
        return f"Visits fell 3 weeks in a row ({' -> '.join(map(str, last))} a week).", {"last_weeks": last}


def rule_routine_break(p):
    """At least 60% of baseline visits were within 90 minutes of their usual time, and either they came on at
    most 1 of their usual days in 3 weeks (when a normal 3 weeks had 3+), or most recent visits were 3+ hours off."""
    if not regular(p) or (p["time_consistency"] or 0) < 0.6:
        return None
    when = " ".join(x for x in [(p["usual_days"] or "").replace(", ", "/"), p["usual_time_window"]] if x)
    numbers = {"usual_days": p["usual_days"], "usual_time": p["usual_time_window"],
               "usual_day_hits": p["recent_usual_day_hits"], "usual_day_hits_before": p["usual_day_hits_before"],
               "off_hours_share": p["recent_off_hours_share"]}
    if p["usual_days"] and p["recent_usual_day_hits"] <= 1 and p["usual_day_hits_before"] >= 3:
        return (f"Usually comes {when} but came on only {p['recent_usual_day_hits']} of those days in the last "
                f"3 weeks (normally about {num(p['usual_day_hits_before'])}).", numbers)
    if (p["recent_off_hours_share"] or 0) > 0.5 and p["recent_visits_per_week"] * 3 >= 2:
        return f"Usually comes {when} but most recent visits were 3+ hours off that time.", numbers


def rule_payment_problem(p):
    """At least 1 declined payment in the last 30 days."""
    if (p["declined_payments_30d"] or 0) >= 1:
        return (f"{p['declined_payments_30d']} declined payment(s) in the last 30 days.",
                {"declined_payments_30d": p["declined_payments_30d"]})


def rule_class_dropoff(p):
    """Has a regular class (attended 3+ times in the baseline) and skipped it for 3 weeks, or 2+ no-shows/late cancels."""
    if p["classes_attended_baseline"] is None:
        return None  # no class file uploaded
    stopped = p["regular_class"] is not None and p["attended_regular_class_recent"] == 0
    misses = p["no_shows_recent"] + p["late_cancels_recent"]
    if stopped or misses >= 2:
        text = f"Stopped attending {p['regular_class']}. " if stopped else ""
        if misses >= 2:
            text += f"{p['no_shows_recent']} no-show(s) and {p['late_cancels_recent']} late cancel(s) in 3 weeks."
        return text.strip(), {"regular_class": p["regular_class"], "no_shows": p["no_shows_recent"],
                              "late_cancels": p["late_cancels_recent"]}


def rule_spending_stop(p):
    """Something they bought 3+ times in the baseline not bought for 4 weeks, or monthly spend at or below 50% of
    the baseline (needs 3+ baseline purchases)."""
    if p["purchases_baseline"] is None:
        return None  # no payment file uploaded
    last = patterns.to_date(p["last_purchase_date"])
    days = (patterns.to_date(p["as_of"]) - last).days if last else None
    before, now = p["spend_baseline_per_month"], p["spend_recent_per_month"]
    numbers = {"recurring_purchase": p["recurring_purchase"], "days_since_purchase": days,
               "spend_baseline": before, "spend_recent": now}
    if p["recurring_purchase"] and days is not None and days >= 28:
        return f"Used to buy {p['recurring_purchase']} regularly, nothing in {days} days.", numbers
    if before and p["purchases_baseline"] >= 3 and now <= 0.5 * before:
        return f"Spending fell from about ${before:,.0f} to ${now:,.0f} a month.", numbers


# In priority order: the first one found is the flag's main type
RULES = {f.__name__[5:]: f for f in [rule_gone_silent, rule_declining_regular, rule_new_no_routine,
                                       rule_steady_slide, rule_routine_break, rule_payment_problem,
                                       rule_class_dropoff, rule_spending_stop]}
VISIT_RULES = ["declining_regular", "gone_silent", "steady_slide", "routine_break"]  # need 11 weeks of check-ins
MINOR_RULES = ["steady_slide", "routine_break", "class_dropoff", "spending_stop", "payment_problem"]
LABELS = {name: name.replace("_", " ").capitalize() for name in RULES}
RULE_TABLE = [(LABELS[name], " ".join(rule.__doc__.split())) for name, rule in RULES.items()]
SEVERITY_TABLE = [
    ("High", "Gone silent; or declining regular plus any other signal; or a payment problem plus any visit signal"),
    ("Medium", "Declining regular on its own; new with no routine; or 2+ of the other signals"),
    ("Low", "Any one of the other signals on its own"),
]
SEVERITY_RANK = {"High": 3, "Medium": 2, "Low": 1}


def find_signals(profile, visit_rules=True):
    """{rule name: {"text": sentence, ...numbers}} for every rule that fires."""
    found = {}
    for name, rule in RULES.items():
        result = rule(profile) if visit_rules or name not in VISIT_RULES else None
        if result:
            found[name] = {"text": result[0], **result[1]}
    return found


def combine_severity(signals):
    found = set(signals)
    if ("gone_silent" in found or ("declining_regular" in found and len(found) > 1)
            or ("payment_problem" in found and found & set(VISIT_RULES))):
        return "High"
    if found == {"declining_regular"} or "new_no_routine" in found or len(found & set(MINOR_RULES)) >= 2:
        return "Medium"
    return "Low" if found else None


def update_outcomes(conn, still_flagged=()):
    """Canceled members' flags close as Canceled. Members back to 75%+ of their baseline in each of the last
    2 weeks (and no rule firing any more) close as Re-engaged."""
    done = {"Re-engaged": 0, "Canceled": 0}
    for flag in conn.execute("SELECT id, member_id FROM flags WHERE status != 'Dismissed' AND outcome = 'Open'").fetchall():
        p = patterns.get_profile(conn, flag["member_id"])
        if p is None:
            continue
        outcome = None
        if (p["status"] or "").lower() in ("canceled", "cancelled", "inactive"):
            outcome = "Canceled"
        elif (p["baseline_visits_per_week"] and flag["member_id"] not in still_flagged
              and min(p["weekly_counts"][-2:]) >= 0.75 * p["baseline_visits_per_week"]):
            outcome = "Re-engaged"
        if outcome:
            conn.execute("UPDATE flags SET outcome = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                         (outcome, flag["id"]))
            done[outcome] += 1
    return done


def save_flag(conn, p, evidence, severity, flag_id=None):
    names = [name for name in RULES if name in evidence]  # priority order
    values = (names[0], json.dumps(names), severity, json.dumps(evidence),
              p["baseline_visits_per_week"] - p["recent_visits_per_week"] if p["baseline_visits_per_week"] else None,
              " ".join(evidence[name].get("text", "") for name in names), prices.revenue_at_risk(p["member_id"]))
    if flag_id:
        conn.execute("UPDATE flags SET flag_type = ?, signals = ?, severity = ?, flag_evidence = ?, visit_drop = ?, "
                     "reason = ?, revenue_at_risk = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
                     values + (flag_id,))
    else:
        conn.execute("INSERT INTO flags (flag_type, signals, severity, flag_evidence, visit_drop, reason, "
                     "revenue_at_risk, member_id, explanation_source, status, outcome) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'template', 'New', 'Open')", values + (p["member_id"],))


def run_flagging(conn, username):
    """Check every profile. One open flag per member: new signals are merged in, never duplicated."""
    weeks = patterns.weeks_of_checkins(conn)
    visit_rules = weeks >= patterns.WEEKS_NEEDED
    note = "" if visit_rules else f" Visit rules skipped: need 11 weeks of check-ins, have {weeks}."

    at_risk = {}
    for (member_id,) in conn.execute("SELECT member_id FROM member_profiles").fetchall():
        p = patterns.get_profile(conn, member_id)
        # Only active members on a plan that renews (not class packs or $0 plans)
        if (p["status"] or "active").lower() == "active" and p["is_recurring"] != 0:
            found = find_signals(p, visit_rules)
            if found:
                at_risk[member_id] = (p, found)

    outcomes = update_outcomes(conn, at_risk)
    new = updated = 0
    for member_id, (p, found) in at_risk.items():
        flag = conn.execute("SELECT * FROM flags WHERE member_id = ? AND status != 'Dismissed' AND outcome = 'Open'",
                            (member_id,)).fetchone()
        if flag:  # merge into the open flag, and never lower its severity
            old = json.loads(flag["flag_evidence"] or "{}")
            merged = {**old, **found}
            severity = max(combine_severity(merged), flag["severity"] or "Low", key=SEVERITY_RANK.get)
            if set(merged) != set(old) or severity != flag["severity"]:
                save_flag(conn, p, merged, severity, flag["id"])
                updated += 1
            continue
        # 28 days of quiet after a Dismiss, unless the member is now High
        last = conn.execute("SELECT status, updated_at FROM flags WHERE member_id = ? ORDER BY id DESC LIMIT 1",
                            (member_id,)).fetchone()
        dismissed_lately = (last and last["status"] == "Dismissed" and
                            datetime.now() - datetime.fromisoformat(last["updated_at"]) < timedelta(days=28))
        if not dismissed_lately or combine_severity(found) == "High":
            save_flag(conn, p, found, combine_severity(found))
            new += 1
    conn.commit()

    message = f"Flagging run: {new} new, {updated} updated"
    queries.log_action(username, message, note.strip())
    counts = dict(conn.execute("SELECT severity, COUNT(*) FROM flags WHERE status != 'Dismissed' "
                               "AND outcome = 'Open' AND severity IS NOT NULL GROUP BY severity").fetchall())
    return {"new": new, "updated": updated, "outcomes": outcomes, "message": message + "." + note,
            "counts": {level: counts.get(level, 0) for level in SEVERITY_RANK}}


def get_ranked_flags(conn, statuses, severities=("High", "Medium", "Low")):
    """Open flags, most urgent first: severity, then revenue at risk (unknown last), then the biggest visit drop."""
    statuses, severities = list(statuses) or [""], list(severities) or [""]
    df = pd.read_sql_query(f"""
        SELECT f.id AS flag_id, m.member_id, m.name, m.plan, f.severity, f.signals, f.reason,
               f.revenue_at_risk, f.status, p.days_since_last_visit
        FROM flags f JOIN members m ON m.member_id = f.member_id
        LEFT JOIN member_profiles p ON p.member_id = f.member_id
        WHERE f.outcome = 'Open' AND f.status IN ({", ".join("?" * len(statuses))})
          AND f.severity IN ({", ".join("?" * len(severities))})
        ORDER BY CASE f.severity WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
                 f.revenue_at_risk IS NULL, f.revenue_at_risk DESC, f.visit_drop IS NULL, f.visit_drop DESC
    """, conn, params=statuses + severities)
    df["signals"] = df["signals"].map(lambda text: ", ".join(LABELS[s] for s in json.loads(text or "[]")))
    return df


def run_all(username):
    """Build profiles, then flag. Used after an upload and by Settings > Re-run flagging."""
    conn = get_connection()
    try:
        if patterns.build_profiles(conn)["as_of"] is None:
            return {"new": 0, "updated": 0, "outcomes": {"Re-engaged": 0, "Canceled": 0},
                    "counts": {"High": 0, "Medium": 0, "Low": 0}, "message": "No check-ins yet, nothing to check."}
        return run_flagging(conn, username)
    finally:
        conn.close()
