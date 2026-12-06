"""
Fake exports with problems the owner has to look at. Every name and ID is made up.
Run with:  python tests/test_files/02_needs_owner_review/make_files.py
Same output every time (random.seed(2)). "As of" date: 2026-11-30.
"""

import csv
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 11, 30)
WEEKS = 4  # on purpose: the app needs 11
START = AS_OF - timedelta(days=WEEKS * 7 - 1)

FIRST_NAMES = ["Ava", "Ben", "Cleo", "Dev", "Eli", "Faye", "Gus", "Hope", "Ian", "June", "Kurt", "Lola",
               "Max", "Nell", "Oscar", "Pia", "Reed", "Sky", "Theo", "Uma", "Vic", "Wren", "Yael", "Zack"]
LAST_NAMES = ["Archer", "Blake", "Chen", "Dixon", "Evans", "Flynn", "Grant", "Hughes", "Ito", "James",
              "Kent", "Lopez", "Moss", "Nguyen", "Olsen", "Perez", "Reyes", "Stone", "Torres", "Webb"]

# The last two plans are NOT in plan_prices.csv, so the owner is asked to price them
PRICED_PLANS = {"Basic Monthly": 29, "Student Monthly": 24, "Premium Monthly": 59,
                "Family Monthly": 99, "Annual Paid In Full": 45, "10 Class Pack": 0}
PLANS = list(PRICED_PLANS) + ["Corporate Plan", "Senior Monthly"]
PLAN_WEIGHTS = [30, 10, 20, 8, 8, 4, 12, 8]


def write_csv(name, columns, rows):
    with open(os.path.join(HERE, name), "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    return len(rows)


def make_members(count):
    ids = random.sample(range(20_000, 99_999), count)
    barcodes = random.sample(range(10_000_000, 99_999_999), count)
    members = []
    for i in range(count):
        members.append({
            "id": str(ids[i]),
            "barcode": str(barcodes[i]),
            "name": f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
            "plan": random.choices(PLANS, PLAN_WEIGHTS)[0],
            "joined": AS_OF - timedelta(days=random.randint(60, 900)),
            "visits": sorted(random.sample(range(WEEKS * 7), random.randint(2, 14))),
        })
    return members


def visit_time(member, day_number):
    day = START + timedelta(days=day_number)
    return day, random.choice([6, 7, 12, 17, 18, 19]), random.randint(0, 59)


def main():
    random.seed(2)
    members = make_members(320)
    counts = {}

    counts["members.csv"] = write_csv(
        "members.csv", ["User ID", "Name", "Barcode", "Plan", "Join Date", "Status"],
        [[m["id"], m["name"], m["barcode"], m["plan"], m["joined"].isoformat(), "Active"] for m in members])

    write_csv("plan_prices.csv", ["Plan", "Monthly Price"],
              [[plan, f"{price:.2f}"] for plan, price in PRICED_PLANS.items()])

    # Split members into groups, one file per problem
    group_a, group_b, group_c = members[:120], members[120:220], members[220:]

    # 1. Unclear headers: Ref = User ID, When = date and time, Tier = plan
    rows = []
    for m in group_a:
        for n in m["visits"]:
            day, hour, minute = visit_time(m, n)
            rows.append([m["id"], f"{day.isoformat()} {hour:02d}:{minute:02d}", m["plan"]])
    counts["visits_unclear_headers.csv"] = write_csv("visits_unclear_headers.csv", ["Ref", "When", "Tier"], rows)

    # 2. Check-ins keyed by Barcode, not User ID
    rows = []
    for m in group_b:
        for n in m["visits"]:
            day, hour, minute = visit_time(m, n)
            rows.append([m["barcode"], f"{day.month}/{day.day}/{day.year}", f"{hour:02d}:{minute:02d}"])
    counts["checkins_by_barcode.csv"] = write_csv(
        "checkins_by_barcode.csv", ["Barcode", "Check-In Date", "Check-In Time"], rows)

    # 3. Three date styles in one column: 11/04/2026, 2026-11-05 and 5-Nov-26
    rows = []
    for m in group_c:
        for n in m["visits"]:
            day, _, _ = visit_time(m, n)
            style = random.choice(["us", "iso", "short"])
            if style == "us":
                text = f"{day.month:02d}/{day.day:02d}/{day.year}"
            elif style == "iso":
                text = day.isoformat()
            else:
                text = f"{day.day}-{day.strftime('%b')}-{day.strftime('%y')}"
            rows.append([m["id"], text])
    counts["mixed_date_formats.csv"] = write_csv("mixed_date_formats.csv", ["User ID", "Visit Date"], rows)

    # 4. Check-ins for people who aren't in the member list (25 of 60 rows)
    rows = []
    for m in random.sample(members, 35):
        day, hour, minute = visit_time(m, random.randint(0, WEEKS * 7 - 1))
        rows.append([m["id"], day.isoformat(), f"{hour:02d}:{minute:02d}"])
    for fake_id in random.sample(range(100_000, 999_999), 25):
        day, hour, minute = visit_time(members[0], random.randint(0, WEEKS * 7 - 1))
        rows.append([str(fake_id), day.isoformat(), f"{hour:02d}:{minute:02d}"])
    random.shuffle(rows)
    counts["checkins_unknown_members.csv"] = write_csv(
        "checkins_unknown_members.csv", ["User ID", "Checkin Date", "Checkin Time"], rows)

    for name, rows in counts.items():
        print(f"{name}: {rows} rows")


if __name__ == "__main__":
    main()
