"""
One wide spreadsheet export: member details repeated on every visit row.
Semicolon-separated, UTF-8 with a BOM, dates written day/month/year, prices like "49,00 EUR" or "$49".
Every name and ID is made up.
Run with:  python tests/test_files/04_format_spreadsheet_export/make_files.py
Same output every time (random.seed(4)). "As of" date: 2026-11-30.
"""

import csv
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 11, 30)
WEEKS = 13
START = AS_OF - timedelta(days=WEEKS * 7 - 1)

FIRST_NAMES = ["Anke", "Bram", "Chiara", "Dirk", "Elif", "Femke", "Giulia", "Henrik", "Ilse", "Joris",
               "Katja", "Lars", "Marit", "Nils", "Olga", "Pieter", "Renate", "Sanne", "Timo", "Wouter"]
LAST_NAMES = ["Bakker", "de Jong", "Fischer", "Hansen", "Jansen", "Koch", "Larsen", "Meyer", "Novak",
              "Peters", "Rossi", "Schmidt", "van Dijk", "Visser", "Weber", "Wagner"]
PLANS = {"Basic Monthly": 29, "Student Monthly": 24, "Premium Monthly": 59,
         "Family Monthly": 99, "Annual Paid In Full": 45, "10 Class Pack": 0}
PLAN_WEIGHTS = [35, 12, 25, 10, 10, 8]


def day_first(day):
    return f"{day.day:02d}/{day.month:02d}/{day.year}"


def fee(price):
    if random.random() < 0.5:
        return f"{price},00 EUR"
    return f"${price}"


def main():
    random.seed(4)
    rows = []
    member_count = 305
    for number in range(1, member_count + 1):
        member_no = f"M-{number:05d}"
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        plan = random.choices(list(PLANS), PLAN_WEIGHTS)[0]
        joined = AS_OF - timedelta(days=random.randint(30, 1200))
        price = fee(PLANS[plan])

        days = random.sample(range(7), random.randint(1, 4))
        visits = []
        day = max(START, joined)
        while day <= AS_OF:
            if day.weekday() in days and random.random() < 0.8:
                visits.append(day)
            day += timedelta(days=1)
        if not visits:
            visits = [AS_OF - timedelta(days=random.randint(0, 6))]

        for visit in visits:
            rows.append([member_no, name, plan, price, day_first(joined), day_first(visits[-1]),
                         day_first(visit), "Front desk"])

    columns = ["Member No.", "Full Name", "Plan Type", "Monthly Fee", "Join Date", "Last Visit",
               "Visit Date", "Notes"]
    # utf-8-sig writes the BOM that Excel adds to "CSV UTF-8" files
    with open(os.path.join(HERE, "gym_export.csv"), "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(columns)
        writer.writerows(rows)

    with open(os.path.join(HERE, "plan_prices.csv"), "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Plan", "Monthly Price"])
        writer.writerows([[plan, f"{price:.2f}"] for plan, price in PLANS.items()])

    print(f"gym_export.csv: {len(rows)} rows, {member_count} members")
    print(f"plan_prices.csv: {len(PLANS)} rows")


if __name__ == "__main__":
    main()
