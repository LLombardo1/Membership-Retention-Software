"""
Makes fake ClubReady-style CSV exports for testing. All names and numbers are made up.
Run with:  python tests/test_files/01_clubready/make_files.py
The output is the same every time (random.seed(42)).
"""

import csv
import math
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 11, 30)
WEEKS = 14
START = AS_OF - timedelta(days=WEEKS * 7 - 1)  # first day of week 1
BASELINE_WEEKS = 11

MEMBER_COLUMNS = ["User ID", "Name", "Barcode", "Active?", "Email", "Cell Phone", "Phone",
                  "Work Phone", "Unused Credits (All Packages)", "Package"]
CHECKIN_COLUMNS = ["Club State", "Checkin Date", "Checkin Time", "ClubReady Member ID", "Denied Checkin",
                   "External Member ID", "Member Name", "Member First Name", "Member Last Name",
                   "Barcode", "Membership Type", "Prospect Type", "DOB"]
CLASS_COLUMNS = ["Class Date", "Class Time", "Class Name", "Instructor", "Client Name",
                 "User ID", "Barcode", "Status"]
PAYMENT_COLUMNS = ["Transaction Date", "User ID", "Client Name", "Description", "Amount",
                   "Payment Type", "Status"]
PLANTED_COLUMNS = ["User ID", "Barcode", "case_type", "note"]

FIRST_NAMES = ["Aiden", "Bella", "Carlos", "Dana", "Elijah", "Fiona", "Gabe", "Hana", "Isaac", "Jada",
               "Kai", "Lena", "Marco", "Nina", "Owen", "Priya", "Quinn", "Rosa", "Sam", "Tara",
               "Umar", "Vera", "Wes", "Ximena", "Yusuf", "Zoe", "Andre", "Brooke", "Cody", "Daria",
               "Ethan", "Gia", "Hector", "Ivy", "Jonah", "Kira", "Liam", "Maya", "Noel", "Olivia",
               "Pablo", "Rhea", "Seth", "Talia", "Victor", "Willa", "Xavier", "Yara", "Zane", "Mila"]
LAST_NAMES = ["Abbott", "Barnes", "Castillo", "Duran", "Ellis", "Foster", "Garza", "Hayes", "Ibarra",
              "Jensen", "Keller", "Lowe", "Marsh", "Nolan", "Ortega", "Pruitt", "Quintero", "Ramos",
              "Sutton", "Tran", "Underwood", "Vance", "Whitaker", "Yoder", "Zamora", "Bishop", "Crane",
              "Delgado", "Easton", "Fuller", "Gentry", "Holt", "Irwin", "Juarez", "Kemp", "Lyons",
              "Mendez", "Nash", "Osborne", "Park", "Rowe", "Salinas", "Tate", "Valdez", "Wolfe"]

# Package name -> monthly price. ClubReady exports don't include prices, so these go in plan_prices.csv.
# Annual Paid In Full is the monthly equivalent of a $540 year; a class pack has no monthly price.
PACKAGES = {"Basic Monthly": 29, "Premium Monthly": 59, "Family Monthly": 99,
            "Student Monthly": 24, "Annual Paid In Full": 45, "10 Class Pack": 0}
ANNUAL_PAYMENT = 540
CLASS_PACK_PAYMENT = 150
PACKAGE_WEIGHTS = [35, 25, 10, 12, 10, 8]
CLASSES = {"Spin": "Coach Rivera", "Yoga": "Coach Lindqvist", "HIIT": "Coach Okafor",
           "Pilates": "Coach Brandt", "Bootcamp": "Coach Mbeki"}
RETAIL = {"Protein Shake": 6.50, "Bottled Water": 2.00, "Gym T-Shirt": 25.00, "Pre-Workout": 39.99}

# How many of each planted case the 350-member file gets
PLANTED = {"declining_regular": 45, "new_no_routine": 20, "decoy_dip": 7, "decoy_low": 7, "decoy_new": 6}


# ---------- formatting helpers ----------

def us_date(day):
    return f"{day.month}/{day.day}/{day.year}"


def us_time(hour, minute):
    suffix = "AM" if hour < 12 else "PM"
    return f"{(hour - 1) % 12 + 1}:{minute:02d} {suffix}"


def money(amount):
    return f"${amount:,.2f}"


def phone():
    return f"(561) 555-{random.randint(100, 9999):04d}"


def write_csv(path, columns, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    return len(rows)


# ---------- members and their routines ----------

def make_members(count, planted):
    ids = random.sample(range(100_000, 10_000_000), count)
    barcodes = random.sample(range(1, 10_000_000_000), count)
    members = []
    for i in range(count):
        first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
        rate = random.uniform(0.5, 6)
        members.append({
            "id": str(ids[i]),
            "barcode": f"{barcodes[i]:010d}",
            "first": first,
            "last": last,
            "active": random.random() < 0.92,
            "package": random.choices(list(PACKAGES), PACKAGE_WEIGHTS)[0],
            "dob": date(random.randint(1955, 2007), random.randint(1, 12), random.randint(1, 28)),
            "case": "normal",
            "rate": rate,
            "days": random.sample(range(7), min(7, math.ceil(rate) + 1)),
            "hour": random.choice([5, 6, 6, 7, 8, 9, 12, 16, 17, 17, 18, 18, 19, 20]),
            "class": None,
            "stopped_class": False,
            "note": "",
        })

    # Planted cases go to random active members
    active = [m for m in members if m["active"]]
    chosen = random.sample(active, sum(planted.values()))
    for case, how_many in planted.items():
        for member in chosen[:how_many]:
            member["case"] = case
        chosen = chosen[how_many:]

    # About 40% of the established members have a regular weekly class
    for member in members:
        is_new = member["case"] in ("new_no_routine", "decoy_new")
        if not is_new and random.random() < 0.4:
            member["class"] = random.choice(list(CLASSES))
            member["class_day"] = random.choice(member["days"])
    return members


def steady_weeks(rate):
    """Visits per week that average out to `rate`, with a little noise."""
    counts = []
    carry = random.random()
    for _ in range(WEEKS):
        carry += rate
        visits = int(carry)
        carry -= visits
        if rate >= 2 and random.random() < 0.2:
            visits += random.choice([-1, 1])
        counts.append(max(0, min(visits, 7)))
    return counts


def average(numbers):
    return sum(numbers) / len(numbers)


def weekly_counts(member):
    """How many times the member visits in each of the 14 weeks."""
    case = member["case"]
    if case == "decoy_dip":
        usual = random.randint(2, 5)
        counts = [usual] * WEEKS
        counts[12] = 0  # one bad week, then back to normal
        member["note"] = f"decoy: {usual}/wk, skipped week 13 only, back to normal in week 14"
        return counts
    if case == "decoy_low":
        member["note"] = "decoy: always 1 visit/wk, low but steady"
        return [1] * WEEKS
    if case == "declining_regular":
        member["rate"] = random.uniform(2.5, 6)
        while True:
            counts = steady_weeks(member["rate"])[:BASELINE_WEEKS]
            counts += [int(member["rate"] * random.uniform(0, 0.45)) for _ in range(3)]
            before, after = average(counts[:BASELINE_WEEKS]), average(counts[BASELINE_WEEKS:])
            if before >= 2 and after <= 0.5 * before:
                break
        member["note"] = f"baseline {before:.1f}/wk, last 3 weeks {after:.1f}/wk"
        if member["class"] and random.random() < 0.5:
            member["stopped_class"] = True
            member["note"] += f"; stopped going to {member['class']}"
        return counts
    # Normal members: keep trying until the last 3 weeks look like their usual weeks
    while True:
        counts = steady_weeks(member["rate"])
        before, after = average(counts[:BASELINE_WEEKS]), average(counts[BASELINE_WEEKS:])
        if after >= 0.75 * before and sum(counts[:2]) > 0:
            return counts


def pick_days(member, week, visits):
    """Which days of a week the member comes in."""
    week_start = START + timedelta(days=7 * week)
    usual = [week_start + timedelta(days=d) for d in range(7)
             if (week_start + timedelta(days=d)).weekday() in member["days"]]
    others = [week_start + timedelta(days=d) for d in range(7)
              if week_start + timedelta(days=d) not in usual]
    days = random.sample(usual, min(visits, len(usual)))
    days += random.sample(others, visits - len(days))
    # Regular class-goers come in on class day when they come at all
    keeps_class = member["class"] and not (member["stopped_class"] and week >= BASELINE_WEEKS)
    class_day = [d for d in usual if d.weekday() == member.get("class_day")]
    if keeps_class and visits and class_day and class_day[0] not in days:
        days[0] = class_day[0]
    return days


def new_member_days(member):
    """Visit days for members whose first check-in is in the last 6 weeks."""
    first = AS_OF - timedelta(days=random.randint(15, 40))
    if member["case"] == "new_no_routine":
        days = [first]
        later = first + timedelta(days=random.randint(14, 20))
        while later <= AS_OF and random.random() < 0.6:
            days.append(later)
            later += timedelta(days=random.randint(6, 12))
        member["note"] = f"first visit {us_date(first)}, 1 visit in first 14 days, {len(days)} visits total"
    else:
        days = [first + timedelta(days=d) for d in range((AS_OF - first).days + 1) if random.random() < 0.6]
        if days[0] != first:
            days.insert(0, first)
        early = len([d for d in days if d < first + timedelta(days=14)])
        member["note"] = f"decoy: new member, first visit {us_date(first)}, {early} visits in first 14 days"
    return days


def visit_days(member):
    if member["case"] in ("new_no_routine", "decoy_new"):
        return new_member_days(member)
    days = []
    for week, visits in enumerate(weekly_counts(member)):
        days += pick_days(member, week, visits)
    return sorted(days)


# ---------- building each file ----------

def member_row(member):
    first, last = member["first"], member["last"]
    return [member["id"], f"{last}, {first}", member["barcode"], "Yes" if member["active"] else "No",
            f"{first.lower()}.{last.lower()}@example.com", phone(), phone(), phone() if random.random() < 0.3 else "",
            random.randint(0, 8), member["package"]]


def checkin_row(member, day, denied="No"):
    hour = member["hour"] + (random.choice([-1, 1]) if random.random() < 0.2 else 0)
    hour = max(5, min(hour, 21))
    return ["FL", us_date(day), us_time(hour, random.randint(0, 59)), member["id"], denied,
            f"EXT-{random.randint(10000, 99999)}" if random.random() < 0.03 else "",
            f"{member['last']}, {member['first']}", member["first"], member["last"], member["barcode"],
            member["package"], "Guest Pass" if random.random() < 0.01 else "", us_date(member["dob"])]


def make_checkins(members, messy):
    rows = []
    for member in members:
        member["visits"] = visit_days(member)
        for day in member["visits"]:
            rows.append(checkin_row(member, day))

    # About 1% denied check-ins (not visits), on top of the real visits
    for _ in range(len(rows) // 100):
        member = random.choice(members)
        rows.append(checkin_row(member, START + timedelta(days=random.randint(0, WEEKS * 7 - 1)), "Yes"))

    rows.sort(key=lambda row: (row[1].split("/")[2], int(row[1].split("/")[0]), int(row[1].split("/")[1])))
    if messy:
        for _ in range(5):  # rows with no date
            row = list(random.choice(rows))
            row[1] = ""
            rows.insert(random.randint(0, len(rows)), row)
        for _ in range(8):  # exact duplicates, right after the original
            spot = random.randint(0, len(rows) - 1)
            rows.insert(spot + 1, list(rows[spot]))
    return rows


def make_classes(members):
    rows = []
    for member in members:
        if not member["class"]:
            continue
        visits = set(member["visits"])
        for week in range(WEEKS):
            if member["stopped_class"] and week >= BASELINE_WEEKS:
                continue
            week_start = START + timedelta(days=7 * week)
            day = next(week_start + timedelta(days=d) for d in range(7)
                       if (week_start + timedelta(days=d)).weekday() == member["class_day"])
            if day in visits:
                status = "Attended"
            else:
                status = random.choices(["No Show", "Late Cancel", "Cancelled"], [6, 2, 2])[0]
            rows.append([us_date(day), us_time(member["hour"], random.choice([0, 30])), member["class"],
                         CLASSES[member["class"]], f"{member['last']}, {member['first']}",
                         member["id"], member["barcode"], status])
    rows.sort(key=lambda row: (row[0].split("/")[2], int(row[0].split("/")[0]), int(row[0].split("/")[1])))
    return rows


def make_payments(members):
    rows = []
    for member in members:
        first_day = member["visits"][0] if member["visits"] else START
        name = f"{member['last']}, {member['first']}"
        billing_day = random.randint(1, 28)
        package = member["package"]

        def pay(day, description, amount, payment_type="Credit Card"):
            status = "Declined" if random.random() < 0.03 else "Approved"
            rows.append([us_date(day), member["id"], name, description, money(amount), payment_type, status])

        if package.endswith("Monthly"):
            for month in [8, 9, 10, 11]:
                day = date(2026, month, billing_day)
                if first_day <= day <= AS_OF and (member["active"] or month < 11):
                    pay(day, package, PACKAGES[package], random.choice(["Credit Card", "ACH"]))
        elif package == "Annual Paid In Full" and random.random() < 0.25:
            pay(first_day, package, ANNUAL_PAYMENT)
        elif package == "10 Class Pack":
            day = first_day
            while day <= AS_OF:
                pay(day, package, CLASS_PACK_PAYMENT)
                day += timedelta(days=random.randint(28, 42))

        if random.random() < 0.1:  # personal training clients
            pay(first_day, "PT Package - 20 Sessions", 1400)
            day = first_day + timedelta(days=3)
            while day <= AS_OF:
                pay(day, "Personal Training - Single Session", 75)
                day += timedelta(days=14)

        if random.random() < 0.15:  # retail buyers, one item per visit day at most
            for day in random.sample(member["visits"], min(len(member["visits"]), random.randint(1, 6))):
                item = random.choice(list(RETAIL))
                pay(day, item, RETAIL[item], random.choice(["Cash", "Credit Card"]))
    rows.sort(key=lambda row: (row[0].split("/")[2], int(row[0].split("/")[0]), int(row[0].split("/")[1])))
    return rows


def make_member_rows(members, messy):
    rows = [member_row(member) for member in members]
    if messy:
        rows.append(["", "Nobody, Noah", "0000000042", "Yes", "noah.nobody@example.com", phone(), "", "",
                     0, "Basic Monthly"])  # blank User ID
        rows += [list(rows[3]), list(rows[10])]  # exact duplicates
    rows.sort(key=lambda row: row[1])
    return rows


def make_bad_checkins(members):
    """About 30 check-in rows, good and bad, plus the expected result for each row."""
    good = [m for m in members if m["case"] == "normal"][:20]
    day = AS_OF - timedelta(days=1)
    rows = []

    def add(row, expected):
        rows.append((row, expected))

    for member in good[:12]:
        add(checkin_row(member, day), "Loaded")
    barcode_only = checkin_row(good[12], day)
    barcode_only[3] = ""
    add(barcode_only, "Loaded")  # no member ID, but the barcode finds the member
    for member in good[13:16]:
        row = checkin_row(member, day)
        row[3], row[9] = "", ""
        add(row, "Missing member ID")
    for member in good[16:19]:
        row = checkin_row(member, day)
        row[1] = ""
        add(row, "Missing or unreadable check-in date")
    for member in good[:3]:
        row = checkin_row(member, AS_OF)
        row[1] = "13/45/2026"
        add(row, "Missing or unreadable check-in date")
    for fake_id in ["9990001", "9990002", "9990003"]:
        row = checkin_row(good[19], day)
        row[3], row[9] = fake_id, ""
        add(row, "Member ID not found in members")
    for original, _ in rows[:3]:
        add(list(original), "Exact duplicate")
    for member in good[3:6]:
        add(checkin_row(member, AS_OF, denied="Yes"), "Denied check-in (not a visit)")

    expected = [[number + 2, result] for number, (_, result) in enumerate(rows)]
    return [row for row, _ in rows], expected


def make_dataset(folder, member_count, planted, messy):
    members = make_members(member_count, planted)
    if messy:
        accented = random.choice([m for m in members if m["case"] == "normal"])
        accented["first"], accented["last"] = "José", "Peña"

    counts = {}
    checkins = make_checkins(members, messy)
    counts["members_by_package.csv"] = write_csv(os.path.join(folder, "members_by_package.csv"),
                                                 MEMBER_COLUMNS, make_member_rows(members, messy))
    counts["checkin_export.csv"] = write_csv(os.path.join(folder, "checkin_export.csv"), CHECKIN_COLUMNS, checkins)
    counts["class_attendance.csv"] = write_csv(os.path.join(folder, "class_attendance.csv"),
                                               CLASS_COLUMNS, make_classes(members))
    counts["payment_transactions.csv"] = write_csv(os.path.join(folder, "payment_transactions.csv"),
                                                   PAYMENT_COLUMNS, make_payments(members))
    return members, counts


def case_type(case):
    return "decoy" if case.startswith("decoy") else case


def main():
    random.seed(42)
    counts = {}

    members, counts["main"] = make_dataset(HERE, 350, PLANTED, messy=True)

    planted_rows = [[m["id"], m["barcode"], case_type(m["case"]), m["note"]]
                    for m in members if m["case"] != "normal"]
    planted_rows.sort(key=lambda row: (row[2], row[0]))
    counts["main"]["planted_cases.csv"] = write_csv(os.path.join(HERE, "planted_cases.csv"),
                                                    PLANTED_COLUMNS, planted_rows)

    bad_rows, expected = make_bad_checkins(members)
    counts["main"]["bad_rows_checkins.csv"] = write_csv(os.path.join(HERE, "bad_rows_checkins.csv"),
                                                        CHECKIN_COLUMNS, bad_rows)
    write_csv(os.path.join(HERE, "bad_rows_checkins_expected.csv"), ["Row", "Expected"], expected)

    scale = 2000 / 350
    load_planted = {case: round(n * scale) for case, n in PLANTED.items()}
    _, counts["load_test"] = make_dataset(os.path.join(HERE, "load_test"), 2000, load_planted, messy=False)

    write_csv(os.path.join(HERE, "plan_prices.csv"), ["Plan", "Monthly Price"],
              [[plan, f"{price:.2f}"] for plan, price in PACKAGES.items()])

    templates = os.path.join(HERE, "templates")
    write_csv(os.path.join(templates, "members_by_package.csv"), MEMBER_COLUMNS, [])
    write_csv(os.path.join(templates, "checkin_export.csv"), CHECKIN_COLUMNS, [])
    write_csv(os.path.join(templates, "class_attendance.csv"), CLASS_COLUMNS, [])
    write_csv(os.path.join(templates, "payment_transactions.csv"), PAYMENT_COLUMNS, [])
    write_csv(os.path.join(templates, "my_custom_test.csv"), ["Member #", "Visit DT"], [])

    for folder, files in counts.items():
        print(folder)
        for name, rows in files.items():
            print(f"  {name}: {rows} rows")


if __name__ == "__main__":
    main()
