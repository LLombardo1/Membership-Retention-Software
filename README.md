# Member Retention Advisor

CEN4010 final project.

## Purpose
Member Retention Advisor helps independent gyms spot members who are quietly fading out
(visiting less, skipping their usual classes) before they cancel. Staff review flagged
members and follow up with them, and the owner approves escalations and tracks the results.

## Tech used
- **Python 3** with **Streamlit** for the web interface (multi-page app in `pages/`)
- **SQLite** (Python's built-in `sqlite3`) for the database
- **pandas** for tables
- **bcrypt** for password hashing
- **pytest** and Streamlit's `AppTest` for tests

## Project layout
```
app.py              Start here: builds the page menu (only Login until you log in)
page_helpers.py     Shared page code: login check, sidebar, empty state

pages/              One file per screen (only Streamlit code, no SQL)
    login.py  dashboard.py  upload.py  at_risk.py  member_detail.py
    owner_summary.py  members.py  settings.py  help.py

backend/            All the logic (no Streamlit code)
    schema.sql      Every table, in plain SQL
    database.py     Connecting and running SQL
    auth.py         Passwords and logging in
    queries.py      What the pages read from the database, and the activity log
    csv_columns.py  The kinds of CSV data and the column names accepted for each
    csv_reader.py   Reading a CSV and detecting what's in it, saved column mappings
    csv_import.py   Checking rows and saving them
    coverage.py     The data coverage report shown after an import
    prices.py       Plan prices (Settings > Plan Prices) and revenue at risk

tests/              One test file per backend file, plus test_pages.py
    test_files/     4 folders of fake CSV exports to upload by hand
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to work on the code.

## Setup (Mac)
```bash
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Run
```bash
source venv/bin/activate
streamlit run app.py
```
The app opens at http://localhost:8501. Stop it with Ctrl + C.

## Login accounts
| Username | Password | Role |
|----------|----------|------|
| staff | staff123 | Staff |
| owner | owner123 | Owner |

The role comes from the database. Only the Owner can open the Owner Summary page.

## Run tests
```bash
source venv/bin/activate
python -m pytest
```
The tests use their own temporary database, so they never touch `retention.db`.

## Testing with sample exports
`tests/test_files/` has 4 folders of made-up exports, one per gym. Each has a `plan_prices.csv` and one
subfolder per month (`2026-09`, `2026-10`, ...) holding that month's exports. To test one, start with an
empty database, upload `plan_prices.csv`, then upload each month's folder in order (every file in the month
at once). They're never loaded automatically.

| Folder | Months | Scenario |
|--------|--------|----------|
| `01_clubready` | Aug (from the 25th) - Nov | Clean ClubReady exports: members, check-ins, class attendance and payments |
| `02_mindbody_style` | Aug (from the 25th) - Nov | A Mindbody-style client list and visits |
| `03_spreadsheet_export` | Sep - Nov | One semicolon-separated spreadsheet a month, with day/month/year dates and euro prices |
| `04_messy_gym` | Sep - Nov | A gym full of problems. Sep and Oct visits come from an old system whose columns the owner matches once (October reuses it). November has the new system's check-ins, classes and payments, with injection and emoji names, bad prices, Excel-damaged IDs, mixed and impossible dates, barcode-only check-ins, unknown members, declined payments and a Latin-1 file |

## Data
- The database (`retention.db` in the project folder) starts **empty** and creates itself the
  first time the app runs. The only rows it starts with are the two login accounts.
  Deleting it while the app is running is fine: it is rebuilt on the next page load.
- Times are stored in the computer's local time.
- Member data will come **only from CSV uploads** (the Upload CSVs page).
- To start over, stop the app and delete `retention.db`. An empty one is rebuilt on the next run.
  The owner can also use **Clear data** on the Owner Summary page, which keeps the login accounts and the activity log.
- To use a different database file, set the `RETENTION_DB` environment variable,
  e.g. `RETENTION_DB=/path/to/other.db streamlit run app.py`.
- `*.db` files are in `.gitignore`, so the database is never committed.

## CSV format
Upload one or more CSV files on the **Upload CSVs** page. File names don't matter. The app
works out what's in each file from its **column headers**.

| Data | Required columns | Optional columns |
|------|------------------|------------------|
| **Check-ins** (required) | member_id, checkin_time (or checkin_date) | barcode, denied |
| Members | member_id, name (or first_name + last_name) | barcode, join_date, plan, monthly_price, status |
| Class bookings | member_id, class_name, class_time (or class_date) | barcode, attended |
| Purchases | member_id, item, amount, purchase_date | barcode, payment_status |

`barcode` can stand in for `member_id`: a row with no member ID but a known barcode is matched to its member.

**Header matching.** Headers are lowercased, trimmed, and spaces/dashes become underscores, so
`Visit-Date`, `visit date` and `VISIT_DATE` are all the same. These other names are accepted:

| Field | Also accepted |
|-------|---------------|
| member_id | id, member, member_number, member_no, client_id, user_id, clubready_member_id |
| name | full_name, member_name, client_name |
| first_name / last_name | first, last, surname, member_first_name, member_last_name |
| join_date | joined, start_date, member_since |
| plan | membership, plan_name, plan_type, package, membership_type |
| monthly_price | price, monthly_fee, fee, dues |
| status | active (Yes/No and Active/Inactive become active/inactive) |
| checkin_date | check_in_date, visit_date |
| checkin_time | check_in_time, checkin, check_in, timestamp, visit_time, date |
| denied | denied_checkin (rows with Yes are skipped: a denied check-in isn't a visit) |
| class_time | date |
| attended | status (Attended = 1; No Show, Late Cancel, Cancelled = 0) |
| item | product, description |
| amount | price, total |
| purchase_date | transaction_date, date |
| payment_status | status (rows with Declined are skipped) |

These cover the column names in ClubReady's exports. Other details:
- When the date and time are in separate columns (like ClubReady's `Checkin Date` + `Checkin Time`),
  they're joined together.
- Names written "Last, First" (letters only on each side of one comma) are stored as "First Last".
- Email, phone, date of birth and any other extra columns are ignored and never stored.

Extra columns are ignored. Dates can be in common formats (2026-11-30, 11/30/2026, 11/30/26,
5-Nov-26, with or without a time, AM/PM). Prices can include `$`, currency names and commas
(`$1,234.50`, `49,00 EUR`).

**Reading the file.** Columns can be separated by commas, semicolons or tabs (the app checks the
header row). Files can be UTF-8 (with or without Excel's BOM); anything else is read as Latin-1,
with a note. Dates like 05/03/2026 are read month-first (US style) unless some date in the column
starts with a number over 12 (like 25/11/2026), in which case the whole column is read day-first and
the page says so. A column that mixes date styles gets a warning.

**Files that can't be read.** Empty files, header-only files, one-column files, binary files and
Excel files renamed to .csv are rejected with "This file couldn't be read: <reason>. How to fix: <tip>."
Files over 50 MB or 250,000 rows are rejected too. Nothing is stored from a rejected file.

**Plan prices.** Many exports (like ClubReady's) have no prices. The owner sets a monthly price per
plan under **Settings > Plan Prices**, by typing them in or uploading a CSV with `Plan` and
`Monthly Price` columns. A price CSV dropped in with the other files on the Upload page is saved too.
A member's own price wins; otherwise their plan's price is used. Revenue at
risk = monthly price x 12. Every price change is written to the activity log.

**Partial data.** Only check-ins are required. Until a members file has been uploaded, a member is
created for each new member ID in the check-ins, using the name in the file if there is one (otherwise
the ID) and leaving the price unknown. A later members file fills in the real details. Once a members
file has been uploaded, check-ins for unknown member IDs are skipped instead ("Member ID not found in
members"), so a typo in a member ID can never create a fake member.

**Matching members.** Rows are matched to members by their member ID (e.g. ClubReady's User ID or
ClubReady Member ID). If a row has no member ID but has a barcode the app already knows, it's
matched by barcode instead.

**Combined files.** One file can hold several kinds of data, e.g. `member_id, name, plan, price,
checkin_time` on every row. A file only counts as a member list if it has a price, join date or status.
So a check-in export that also shows names (like ClubReady's) is treated as check-ins only, and a
members file with a plain `date` column isn't read as check-ins. Each kind found is saved to its own table, and members are
de-duplicated by member_id. Several files of the same kind are merged and exact duplicates removed.
Members are always imported first, whatever the upload order.

**Column mapping.** If a file's columns can't be recognized, the page shows a small form to match
them, with a 5-row preview. The choice is saved, and the next file with the same headers uses it
automatically ("Used saved mapping"). The owner can delete saved mappings on the **Settings** page.

**Skipped rows.** Rows with a missing member ID, an ID in scientific notation (4.82E+09), a missing,
unreadable, future or pre-2000 date, a missing class name, a negative or non-numeric price/amount (a formula like `=SUM(A1:A9)` counts
as non-numeric), a value over 1,000
characters, an exact duplicate, or a member ID that isn't in members are skipped. Each reason gets one
message with the column, the row numbers and a "How to fix" line. The list can be downloaded as a CSV;
cells that start like a spreadsheet formula (`=`, `+`, `-`, `@`) get a `'` in front so Excel shows them
as text.
Uploading the same data again never creates duplicates.

**Data coverage advisory.** After every import the page shows which kinds of data the app has,
how many rows, the date range, and what each one enables. It also warns about gaps, such as
missing class bookings, plans with no price, or fewer than 11 weeks of check-ins (an 8-week baseline
+ the last 3 weeks), and says how to fix each one. Gaps are never filled with made-up data.

## Known limitations
These parts show "Coming soon" for now:
- Flagging rules and the pattern builder (data imports, but no members get flagged yet)
- AI-written explanations for flags
- Flag actions on Member Detail (Confirm, Dismiss, Mark Contacted, Escalate)
- Approve / Decline on Owner Summary
- Saving the gym details form on Settings (plan prices and column mappings do save)
- Add member
- There is no way to add users or change passwords from the app yet

Import limits:
- A column where every date could be either way round (like 05/03/2026) is read month-first (US style).
- When check-ins only have a barcode, the app tells the owner it matched by barcode; it doesn't ask
  them to pick a column interactively.
- The column-mapping form handles one kind of data per file. Files that combine several kinds
  need recognizable headers.
- Members created from a check-in file without names show their member ID as their name until a members file is uploaded.
- Mindbody-style visit types aren't split into class bookings: every visit counts as a check-in.
