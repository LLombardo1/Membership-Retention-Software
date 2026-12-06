"""
Fake exports laid out like a Mindbody "Client List" and "Visits" report (headers approximated).
Every name and ID is made up.
Run with:  python tests/test_files/03_format_mindbody_style/make_files.py
Same output every time (random.seed(3)). "As of" date: 2026-11-30.
"""

import csv
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 11, 30)
WEEKS = 14
START = AS_OF - timedelta(days=WEEKS * 7 - 1)

FIRST_NAMES = ["Alma", "Bruno", "Celia", "Dario", "Edith", "Felix", "Greta", "Hugo", "Ines", "Jonas",
               "Kenji", "Luz", "Milo", "Nora", "Otto", "Paz", "Rafa", "Sina", "Tomas", "Ursa", "Vito"]
LAST_NAMES = ["Alvarez", "Brooks", "Cruz", "Diaz", "Engel", "Ferris", "Gomez", "Hart", "Iver", "Jung",
              "Klein", "Lund", "Mora", "Novak", "Ochoa", "Pratt", "Rios", "Shaw", "Toro", "Vega"]

PLANS = {"Basic Monthly": 29, "Student Monthly": 24, "Premium Monthly": 59,
         "Family Monthly": 99, "Annual Paid In Full": 45, "10 Class Pack": 0}
PLAN_WEIGHTS = [35, 12, 25, 10, 10, 8]
SERVICES = {"Open Gym": "Gym Access", "Spin 45": "Classes", "Vinyasa Flow": "Classes",
            "HIIT Express": "Classes", "Personal Training": "Appointments"}


def write_csv(name, columns, rows):
    with open(os.path.join(HERE, name), "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    return len(rows)


def main():
    random.seed(3)
    ids = random.sample(range(100_000_000, 999_999_999), 310)
    clients, visits = [], []
    for client_id in ids:
        first, last = random.choice(FIRST_NAMES), random.choice(LAST_NAMES)
        plan = random.choices(list(PLANS), PLAN_WEIGHTS)[0]
        status = random.choices(["Active", "Inactive", "Suspended"], [88, 9, 3])[0]
        since = AS_OF - timedelta(days=random.randint(30, 1500))
        clients.append([str(client_id), first, last, plan, status, f"{since.month}/{since.day}/{since.year}"])

        # A few visits a week on the same days, at the same time
        days = random.sample(range(7), random.randint(1, 4))
        hour = random.choice([6, 7, 9, 12, 17, 18, 19])
        remaining = 10 if plan == "10 Class Pack" else None
        day = max(START, since)
        while day <= AS_OF:
            if day.weekday() in days and random.random() < 0.8 and status == "Active":
                visit_type = random.choice(list(SERVICES))
                if remaining is not None:
                    remaining = remaining - 1 if remaining > 0 else 10
                visits.append([str(client_id), f"{first} {last}", day.isoformat(),
                               f"{hour:02d}:{random.choice([0, 15, 30, 45]):02d}", visit_type,
                               SERVICES[visit_type], plan, "" if remaining is None else remaining])
            day += timedelta(days=1)

    visits.sort(key=lambda row: (row[2], row[3]))
    counts = {
        "client_list.csv": write_csv(
            "client_list.csv", ["Client ID", "First Name", "Last Name", "Membership", "Status", "Member Since"],
            clients),
        "visits.csv": write_csv(
            "visits.csv", ["Client ID", "Client Name", "Visit Date", "Visit Time", "Visit Type",
                           "Service Category", "Pricing Option", "Remaining"], visits),
        "plan_prices.csv": write_csv("plan_prices.csv", ["Plan", "Monthly Price"],
                                     [[plan, f"{price:.2f}"] for plan, price in PLANS.items()]),
    }
    for name, rows in counts.items():
        print(f"{name}: {rows} rows")


if __name__ == "__main__":
    main()
