# ClubReady test files

Fake CSV exports that look like what a gym using **ClubReady** would download. They're for testing
only: the app never loads them by itself, and every name, ID, email and phone number is made up.

## Making the files
```bash
source venv/bin/activate
python tests/test_files/01_clubready/make_files.py
```
The script uses `random.seed(42)` and an "as of" date of **2026-11-30**, so it writes the exact same
files every time.

## How ClubReady exports work
Owners run reports from the **Reports** tab (Members section), pick a date range, and export each
one as CSV with the floppy-disk icon. No single report has everything, so an owner exports several.

| File | Simulates | Headers |
|------|-----------|---------|
| `members_by_package.csv` | "Members By Package" report | **Exact** ClubReady columns |
| `checkin_export.csv` | "Check-In Export" report (Detail tab) | **Exact** ClubReady columns |
| `class_attendance.csv` | A class attendance / booking log report | **Approximated** (see below) |
| `payment_transactions.csv` | A payment transactions report | **Approximated** (see below) |

ClubReady has class attendance and payment reports, but their exact columns aren't public, so
`class_attendance.csv` and `payment_transactions.csv` use realistic made-up headers.

Things to know about the data:
- **No monthly prices.** ClubReady's member reports don't include what a member pays, so prices come
  from `plan_prices.csv` (made-up prices, one per package), uploaded under **Settings > Plan Prices**.
  Without it, the app warns that revenue at risk can't be calculated.
- **Same person, three IDs.** `User ID` (members, classes, payments), `ClubReady Member ID`
  (check-ins) and `Barcode` (members, check-ins, classes) all identify the same member.
- **Denied Checkin = Yes is not a visit.** About 1% of check-in rows were denied at the front desk.
  The app skips them with the reason "Denied check-in (not a visit)".
- **Names** are written "Last, First". The app stores them as "First Last".
- **Private columns are ignored.** Email, phone numbers, DOB, Club State and Unused Credits are
  never stored.

## What's in each file

| File | Rows | Notes |
|------|------|-------|
| `members_by_package.csv` | 353 | 350 members, plus 2 exact duplicate rows and 1 row with a blank User ID. About 92% active. One member is "Peña, José". |
| `checkin_export.csv` | ~15,000 | 14 weeks (8/25/2026 to 11/30/2026). Every member has a routine: visits per week, usual days and usual time. Includes ~1% denied check-ins, 5 rows with no date, and 8 exact duplicates. |
| `class_attendance.csv` | ~1,900 | About 40% of members go to a regular weekly class (Spin, Yoga, HIIT, Pilates or Bootcamp). Status is Attended, No Show, Late Cancel or Cancelled. |
| `payment_transactions.csv` | ~1,300 | Monthly dues (Description = package name), $540 annual payments, $150 class packs, personal training and retail. Amounts look like `$1,400.00`. About 3% are Declined, and the app skips those. |
| `plan_prices.csv` | 6 | Basic Monthly $29, Student Monthly $24, Premium Monthly $59, Family Monthly $99, Annual Paid In Full $45 (a $540 year), 10 Class Pack $0. |
| `expected.csv` | 5 | What the automated test expects from each upload. |
| `planted_cases.csv` | 85 | The answer key (see below). |
| `bad_rows_checkins.csv` | 31 | Check-in rows with problems, for testing the error messages. |
| `bad_rows_checkins_expected.csv` | 31 | What should happen to each row of `bad_rows_checkins.csv`. |
| `load_test/` | | The same 4 files for 2,000 members (~86,000 check-ins), for the speed test. Not committed to git (it's in `.gitignore`); run the script to rebuild it. |
| `templates/` | 0 | Header-only CSVs to fill in by hand. |

## The answer key: planted_cases.csv
Some members were given a pattern on purpose. `planted_cases.csv` lists them:

| Column | Meaning |
|--------|---------|
| User ID, Barcode | Who it is |
| case_type | `declining_regular`, `new_no_routine` or `decoy` |
| note | What their visits look like, e.g. "baseline 3.7/wk, last 3 weeks 0.3/wk" |

- **declining_regular (45):** steady for 11 weeks, then the last 3 weeks are 50% or less of their
  normal visits. Some also stop going to their regular class. *These should be flagged.*
- **new_no_routine (20):** first check-in within the last 6 weeks, and fewer than 2 visits in their
  first 14 days. *These should be flagged.*
- **decoy (20):** look a bit worrying but should **not** be flagged. Three kinds: a one-week dip that
  recovers, a member whose normal is already low (1 visit a week) and stays the same, and a new
  member who did build a routine.
- **Everyone not in the file is normal** and should not be flagged.

When the flagging rules are built, compare the app's flags with this file.

## bad_rows_checkins.csv
Same columns as the Check-In Export. Upload `members_by_package.csv` first, then this file.

| Expected result | Rows |
|-----------------|------|
| Loaded | 13 (one has no member ID but a known Barcode, so the app finds the member) |
| Missing member ID | 3 (no member ID and no barcode) |
| Missing or unreadable check-in date | 6 (3 blank, 3 impossible like 13/45/2026) |
| Member ID not found in members | 3 |
| Exact duplicate | 3 |
| Denied check-in (not a visit) | 3 |

## Templates
`templates/` has header-only versions of the 4 files, to fill in by hand for small experiments.
`my_custom_test.csv` has the headers `Member #` and `Visit DT`, which the app doesn't recognize, so
uploading it shows the column-matching form.

## Uploading them in the app
1. Log in as the owner, open **Settings**, and upload `plan_prices.csv` under **Plan Prices**.
2. Open **Upload CSVs**.
3. Drag all 4 files (`members_by_package.csv`, `checkin_export.csv`, `class_attendance.csv`,
   `payment_transactions.csv`) onto the upload box at once.
4. Click **Import 4 file(s)**.
5. Check the results: 350 members, 14,965 check-ins, the skipped rows and their reasons
   (denied check-ins, 5 rows with no date, duplicates, declined payments). If you skipped step 1,
   **Data coverage** lists the plans that have no price.

To start over, use **Clear data** on the Owner Summary page.

## Automated tests
`tests/test_folders.py` uploads the files in the order of `expected.csv` and checks each result.
`tests/test_clubready_files.py` checks the details (planted members, bad rows, re-imports, privacy and
the 2,000-member load test). If the files haven't been generated, `test_folders.py` runs `make_files.py`
first. `bad_rows_checkins.csv` isn't in `expected.csv`: it's checked row by row instead.
