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

tests/              One test file per backend file, plus test_pages.py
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
| **Check-ins** (required) | member_id, checkin_time | - |
| Members | member_id, name (or first_name + last_name) | email, join_date, plan, monthly_price, status |
| Class bookings | member_id, class_name, class_time | attended (yes/no/1/0/true/false) |
| Purchases | member_id, item, amount, purchase_date | - |

**Header matching.** Headers are lowercased, trimmed, and spaces/dashes become underscores, so
`Visit-Date`, `visit date` and `VISIT_DATE` are all the same. These other names are accepted:

| Field | Also accepted |
|-------|---------------|
| member_id | id, member, member_number, client_id |
| name | full_name, member_name |
| join_date | joined, start_date |
| plan | membership, plan_name |
| monthly_price | price, monthly_fee, fee, dues |
| checkin_time | check_in_time, checkin, check_in, timestamp, visit_time, visit_date, date |
| class_name | class |
| class_time | class_date, date |
| item | product, description |
| amount | price, total |
| purchase_date | date |

Extra columns are ignored. Dates can be in common formats (2026-11-30, 11/30/2026, 11/30/26,
with or without a time, AM/PM). Prices can include `$` and commas (`$1,234.50`).

**Partial data.** Only check-ins are required. If no members file is uploaded, a member is
created for each new member ID in the check-ins, with its ID shown as the name and the price left
unknown. A later members file fills in the real details.

**Combined files.** One file can hold several kinds of data, e.g. `member_id, name, plan, price,
checkin_time` on every row. Each kind found is saved to its own table, and members are
de-duplicated by member_id. Several files of the same kind are merged and exact duplicates removed.
Members are always imported first, whatever the upload order.

**Column mapping.** If a file's columns can't be recognized, the page shows a small form to match
them, with a 5-row preview. The choice is saved, and the next file with the same headers uses it
automatically ("Used saved mapping"). The owner can delete saved mappings on the **Settings** page.

**Skipped rows.** Rows with a missing member ID, a missing or unreadable date, a negative or
non-numeric price/amount, an exact duplicate, or a member ID that isn't in members are skipped.
Each is listed with its row number and reason, and the list can be downloaded as a CSV.
Uploading the same data again never creates duplicates.

**Data coverage advisory.** After every import the page shows which kinds of data the app has,
how many rows, the date range, and what each one enables. It also warns about gaps, such as
missing class bookings, missing prices, or fewer than 11 weeks of check-ins (an 8-week baseline
+ the last 3 weeks). Gaps are never filled with made-up data.

## Known limitations
These parts show "Coming soon" for now:
- Flagging rules and the pattern builder (data imports, but no members get flagged yet)
- AI-written explanations for flags
- Flag actions on Member Detail (Confirm, Dismiss, Mark Contacted, Escalate)
- Approve / Decline on Owner Summary
- Saving Settings
- Add member
- There is no way to add users or change passwords from the app yet

Import limits:
- CSV files must be comma-separated (not semicolons or tabs).
- Dates like 05/03/2026 are read month-first (US style), as May 3.
- The column-mapping form handles one kind of data per file. Files that combine several kinds
  need recognizable headers.
- Members created from check-ins show their member ID as their name until a members file is uploaded.
