"""
Files made to break the importer. The app must never crash, never store bad data,
and always say what's wrong. Every name and ID is made up.
Run with:  python tests/test_files/05_break_the_system/make_files.py
Same output every time (random.seed(5)). "As of" date: 2026-11-30.
"""

import csv
import os
import random
import zipfile
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
AS_OF = date(2026, 11, 30)
START = AS_OF - timedelta(days=14 * 7 - 1)

FIRST_NAMES = ["Ada", "Bo", "Cy", "Di", "Ed", "Flo", "Gil", "Hal", "Ike", "Jo", "Kat", "Lu", "Mo", "Ned"]
LAST_NAMES = ["Ash", "Birch", "Cedar", "Elm", "Fir", "Hazel", "Larch", "Maple", "Oak", "Pine", "Yew"]
PLANS = {"Basic Monthly": 29, "Student Monthly": 24, "Premium Monthly": 59,
         "Family Monthly": 99, "Annual Paid In Full": 45, "10 Class Pack": 0}
CHECKIN_COLUMNS = ["Member ID", "Checkin Date", "Checkin Time"]


def path(name):
    return os.path.join(HERE, name)


def write_csv(name, columns, rows, encoding="utf-8"):
    with open(path(name), "w", newline="", encoding=encoding) as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    return len(rows)


def write_bytes(name, data):
    with open(path(name), "wb") as file:
        file.write(data)
    return 0


def checkin(member_id, day, hour=18, minute=0):
    return [member_id, day.isoformat(), f"{hour:02d}:{minute:02d}"]


def make_xlsx(name):
    """A real (tiny) Excel file, saved with a .csv name."""
    def part(filename):
        return zipfile.ZipInfo(filename, date_time=(2026, 11, 30, 0, 0, 0))  # fixed date: same file every run

    with zipfile.ZipFile(path(name), "w") as book:
        book.writestr(part("[Content_Types].xml"),
                      '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                      'content-types"><Override PartName="/xl/workbook.xml" ContentType="application/'
                      'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>')
        book.writestr(part("xl/workbook.xml"), '<?xml version="1.0"?><workbook><sheets><sheet name="Members" '
                                         'sheetId="1"/></sheets></workbook>')
        book.writestr(part("xl/worksheets/sheet1.xml"), '<?xml version="1.0"?><worksheet><sheetData><row><c t="'
                                                  'inlineStr"><is><t>Member ID</t></is></c></row></sheetData>'
                                                  '</worksheet>')
    return 0


def main():
    random.seed(5)
    counts = {}

    # The base member list. Some IDs start with 0, which Excel likes to drop.
    ids = [f"{n:06d}" for n in random.sample(range(1_000, 999_999), 300)]
    ids[0] = "004512"
    members = []
    for member_id in ids:
        plan = random.choice(list(PLANS))
        joined = AS_OF - timedelta(days=random.randint(100, 900))
        members.append([member_id, f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}", plan,
                        joined.isoformat(), "Active"])
    counts["members.csv"] = write_csv("members.csv", ["Member ID", "Name", "Plan", "Join Date", "Status"], members)
    counts["plan_prices.csv"] = write_csv("plan_prices.csv", ["Plan", "Monthly Price"],
                                          [[plan, f"{price:.2f}"] for plan, price in PLANS.items()])

    # Files that can't be read at all
    counts["empty.csv"] = write_bytes("empty.csv", b"")
    counts["header_only.csv"] = write_csv("header_only.csv", ["Member ID", "Name", "Plan"], [])
    counts["one_column.csv"] = write_csv("one_column.csv", ["Member ID"], [[member_id] for member_id in ids[:20]])
    counts["not_really_a_csv.csv"] = write_bytes(
        "not_really_a_csv.csv", b"\x89PNG\r\n\x1a\n\x00\x00" + bytes(random.randrange(256) for _ in range(4000)))
    counts["spreadsheet_saved_as_csv.csv"] = make_xlsx("spreadsheet_saved_as_csv.csv")

    # Two columns with the same name: the first one is used and the owner is warned
    counts["duplicate_headers.csv"] = write_csv(
        "duplicate_headers.csv", ["User ID", "Name", "User ID", "Plan"],
        [[f"D{n:03d}", f"Dup Tester {n}", f"OLD-{n}", "Basic Monthly"] for n in range(1, 11)])

    # Text that isn't plain UTF-8, or isn't plain English
    counts["latin1_encoded.csv"] = write_csv(
        "latin1_encoded.csv", ["Member ID", "Name", "Plan"],
        [["L001", "José Peña", "Basic Monthly"], ["L002", "Zoë Müller", "Premium Monthly"],
         ["L003", "François Lefèvre", "Student Monthly"], ["L004", "Søren Ångström", "Basic Monthly"],
         ["L005", "Íñigo Núñez", "Family Monthly"]], encoding="latin-1")
    counts["emoji_and_unicode.csv"] = write_csv(
        "emoji_and_unicode.csv", ["Member ID", "Name", "Plan"],
        [["U001", "Zoë 💪 Strong", "Basic Monthly"], ["U002", "李小龙", "Premium Monthly"],
         ["U003", "محمد علي", "Basic Monthly"], ["U004", "Ñandú 🏋️‍♀️", "Student Monthly"],
         ["U005", "Ελένη Παπαδοπούλου", "Family Monthly"], ["U006", "Tomás 👨‍👩‍👧", "Family Monthly"]])
    counts["quotes_commas_newlines.csv"] = write_csv(
        "quotes_commas_newlines.csv", ["Member ID", "Name", "Plan", "Notes"],
        [["Q001", 'Dwayne "The Rock" Jones', "Premium Monthly", "Says \"hi\" a lot"],
         ["Q002", "Mary-Kate O'Neil", "Family Monthly, 2 adults", "Paid, then refunded, then paid"],
         ["Q003", "Sam Lee", "Basic Monthly", "Line one\nLine two\nLine three"],
         ["Q004", "Ann  Extra   Spaces", "Basic Monthly", ""],
         ["Q005", "Comma, In Name", "Basic Monthly", "Written Last, First"]])

    # Things that look like code. They must be stored as plain text.
    counts["injection.csv"] = write_csv(
        "injection.csv", ["Member ID", "Name", "Plan", "Monthly Price"],
        [["I001", "Robert'); DROP TABLE members;--", "Basic Monthly", "29"],
         ["I002", '=HYPERLINK("http://example.com/steal","Click me")', "Basic Monthly", "29"],
         ["I003", "+cmd|' /C calc'!A0", "Basic Monthly", "29"],
         ["I004", "-1+1", "Basic Monthly", "29"],
         ["I005", "@SUM(1+1)*cmd|' /C calc'!A0", "Basic Monthly", "29"],
         ["I006", "1' OR '1'='1", "' OR 1=1 --", "29"],
         ["I007", "<script>alert(1)</script>", "Basic Monthly", "29"],
         ["", "=1+1", "Basic Monthly", "29"],
         ["I009", "Price Is A Formula", "Basic Monthly", "=SUM(A1:A9)"]])

    # One 100,000-character cell in a column the app uses, one in a column it ignores
    counts["huge_values.csv"] = write_csv(
        "huge_values.csv", ["Member ID", "Name", "Plan", "Notes"],
        [["H001", "Normal Name", "Basic Monthly", ""],
         ["H002", "A" * 100_000, "Basic Monthly", ""],
         ["H003", "Long Notes", "Basic Monthly", "B" * 100_000],
         ["H004", "Another Normal", "Basic Monthly", ""]])

    counts["negative_and_zero_prices.csv"] = write_csv(
        "negative_and_zero_prices.csv", ["Member ID", "Name", "Plan", "Monthly Price"],
        [["P001", "Paid Normal", "Basic Monthly", "29"], ["P002", "Free Member", "Staff Comp", "0"],
         ["P003", "Zero Dollars", "Staff Comp", "$0.00"], ["P004", "Negative Price", "Basic Monthly", "-29"],
         ["P005", "Negative Comma", "Basic Monthly", "-5,00 EUR"], ["P006", "Says Free", "Basic Monthly", "free"],
         ["P007", "No Price", "Basic Monthly", ""]])

    # Dates that can't be real visits
    good = [checkin(ids[n], AS_OF - timedelta(days=n + 1)) for n in range(10)]
    future = [[ids[n], "2099-01-0" + str(n + 1), "09:00"] for n in range(5)]
    future.append([ids[5], "12/25/2099", "10:00"])
    counts["future_dates.csv"] = write_csv("future_dates.csv", CHECKIN_COLUMNS, good + future)
    old = [[ids[20], "1900-01-01", "00:00"], [ids[21], "01/01/1900", "00:00"], [ids[22], "1899-12-30", ""],
           [ids[23], "1999-12-31", "23:59"]]
    good_too = [checkin(ids[n], AS_OF - timedelta(days=n), 7) for n in range(30, 40)]
    counts["year_1900_dates.csv"] = write_csv("year_1900_dates.csv", CHECKIN_COLUMNS, good_too + old)

    # IDs damaged by hand or by Excel
    day = AS_OF - timedelta(days=2)
    counts["wrong_ids.csv"] = write_csv("wrong_ids.csv", CHECKIN_COLUMNS, [
        checkin("004512", day, 6), checkin("  004512  ", day, 7),      # spaces are trimmed: loaded
        checkin(ids[1], day, 8),                                        # fine
        checkin("4512", day, 9),                                        # leading zeros lost: not found
        checkin("4.82E+09", day, 10), checkin("1.2e5", day, 11),        # scientific notation
        checkin("", day, 12),                                           # missing
        checkin("00 4512", day, 13),                                    # space inside: not found
    ])

    # About 60,000 check-ins for the speed test (not committed to git)
    seen = set()
    first = datetime(START.year, START.month, START.day, 5, 0)
    while len(seen) < 60_000:
        when = first + timedelta(days=random.randint(0, 97), minutes=random.randint(0, 17 * 60))
        seen.add((random.choice(ids), when))
    rows = [[member_id, when.strftime("%m/%d/%Y"), when.strftime("%I:%M %p")]
            for member_id, when in sorted(seen, key=lambda pair: (pair[1], pair[0]))]
    counts["giant_file.csv"] = write_csv("giant_file.csv", CHECKIN_COLUMNS, rows)

    for name, rows in counts.items():
        print(f"{name}: {rows} rows")


if __name__ == "__main__":
    main()
