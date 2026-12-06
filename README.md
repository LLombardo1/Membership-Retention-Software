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
- **bcrypt** for password hashing, **cryptography** (Fernet) for encrypting member data
- **Gemini** (a plain `requests` call to its REST API) for AI explanations
- **pytest** and Streamlit's `AppTest` for tests

## Project layout
```
app.py              Start here: checks DB_KEY, then builds the menu for each role
page_helpers.py     Shared page pieces: require_login(), page_header(), stat_row(), and the Run report pop-up
flag_cards.py       show_card() for every flag card, and the "Update status" form

pages/              One file per screen (only Streamlit code, no SQL)
    login.py         the login screen (the only page until you log in)
    dashboard.py     both roles (staff see only their own numbers, never money)
    follow_ups.py    "My Follow-ups" for staff, "All Follow-ups" for the owner
    member_detail.py both roles (staff only members assigned to them)
    help.py          both roles, different help for each
    at_risk.py  owner_review.py  upload.py  gym_setup.py      (owner only)

backend/            All the logic (no Streamlit pages)
    schema.sql      Every table, in plain SQL
    database.py     Connecting and running SQL (registers encrypt/decrypt/hash_id for the SQL)
    auth.py         Passwords (bcrypt), logging in, and encryption with DB_KEY
    queries.py      What the pages read from the database, and the activity log
    csv_reader.py   The column names understood for each kind of data, reading a CSV, saved column mappings
    csv_import.py   Checking rows and saving them
    prices.py       Plan prices, revenue at risk, and the data coverage report
    patterns.py     What is normal for each member
    flags.py        The flag rules, severity, and run_all() (the Run report button)
    explain.py      Gemini explanations and the checker
    actions.py      Follow-ups, assignments, owner decisions, counts

tests/              One test file per backend file, plus test_pages.py and test_security.py
    test_files/     4 folders of fake CSV exports to upload by hand
    make_clubready.py   Makes the fake exports in test_files/01_clubready, and the answer key
    gym_builder.py  Small helpers that build fake members for tests
    answer_key/     planted_cases.csv: who the generator planted (read only by test_answer_key, never by the app)
docs/
    validation_results.md   Recall, false flags and speed on the sample files, written by test_answer_key
.streamlit/
    secrets.toml    DB_KEY and your Gemini key (local only, in .gitignore, never committed)
```

## Components (C1-C9)
| Component | Where |
|---|---|
| C1 Import and Validation | `backend/csv_reader.py`, `backend/csv_import.py`, `pages/upload.py` |
| C2 Member Data Store | `backend/schema.sql`, `backend/database.py`, encryption in `backend/auth.py` |
| C3 Pattern Builder | `backend/patterns.py` |
| C4 Flag Detector + Ranker | `backend/flags.py` |
| C5 Explanation Generator | `backend/explain.py` (the Gemini request) |
| C6 Explanation Checker | `backend/explain.py` (`check()`) |
| C7 Staff Review Workspace | `backend/actions.py`, `flag_cards.py`, `pages/follow_ups.py`, `pages/member_detail.py` |
| C8 Owner View | `pages/dashboard.py`, `pages/at_risk.py`, `pages/owner_review.py`, `pages/gym_setup.py`, `backend/prices.py` |
| C9 Access Control and Audit Log | `backend/auth.py`, `page_helpers.require_login()`, the `audit_log` table |

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to work on the code.

## Setup (Mac)
```bash
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
Then make `.streamlit/secrets.toml` (see [Secrets](#secrets)). The app won't start without `DB_KEY`.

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

The role comes from the database. The owner can add more staff logins under **Gym Setup > Staff accounts**.

## Pages
The menu only lists what each role can use. Every page also checks the role itself, so typing an owner
page's address as staff shows "Only the owner can view this page."

| Owner menu | Page | What it shows |
|---|---|---|
| Home | Dashboard | Open Flags, High, Follow-ups Due, Revenue at Risk; follow-ups due and recent activity. Filter by staff member. |
| Members | At-Risk Members | **Run report** at the top (re-run without uploading), then every open flag in one table with filters (name, severity, flag type, staff). Click a row to open the member. |
| Members | Member Detail | One member: Overview, Visits, Classes, Purchases and History tabs, notes, Update status. With no member picked, a member search. |
| Follow-ups | Owner Review | Escalated follow-ups to decide, assigning follow-ups to staff, staff workload |
| Follow-ups | All Follow-ups | Everyone's follow-up cards in four tabs: To do, Contacted, Escalated, Done |
| Data | Upload CSVs | Drop CSV files, match unknown columns, **Import files** (only saves rows), then **Run report**: a pop-up to choose AI on or off, and a progress screen (profiles, at-risk members, AI or templates) |
| Admin | Gym Setup | Plan prices, Flagging rules (and whether AI is on), Staff accounts, Gym, Column mappings, Activity log (and Clear data) |
| Admin | Help | The owner's guide |

| Staff menu | Page | What it shows |
|---|---|---|
| Home | Dashboard | Follow-ups Due, High, Contacted This Week, Done This Week, and their follow-ups due |
| My Work | My Follow-ups | Only the follow-ups the owner assigned to them, in the same four tabs |
| My Work | Member Detail | Only members with a follow-up assigned to them (no prices or purchases) |
| Help | Help | The staff guide: daily routine, buttons, statuses, rules. Nothing about uploads, prices or settings. |

"Logged in as ... (role)" and **Log out** are at the bottom of the menu. The backend checks the role too:
staff can only change follow-ups assigned to them, and only the owner can assign follow-ups or approve and
decline requests.

## Run tests
```bash
source venv/bin/activate
python -m pytest
```
The tests use their own temporary database, so they never touch `retention.db`. They never call Gemini
(the request is replaced by a fake) and they pass without a `secrets.toml`: each run makes its own
throwaway DB_KEY.

To refresh `docs/validation_results.md` after changing a rule, run `WRITE_VALIDATION=1 python -m pytest
tests/test_flagging.py`. A normal test run writes it to a temporary folder instead.

## Testing with sample exports
**Quick demo:** on **Upload CSVs** the owner has 4 buttons above the uploader: **ClubReady (Main build)**,
**Test gym: Mindbody**, **Test gym: Spreadsheet** and **Bad files**. Each one clears the member data and
imports that sample gym month by month; then click **Run report**. (Bad files' old-system visit files need
their columns matched, so the app lists them to upload by hand.)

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
  The owner can also use **Clear data** under **Gym Setup > Activity log**, which keeps the login accounts and the activity log.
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
| payment_status | status (Declined payments aren't income; they're kept only for the payment-problem check) |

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
the page says so.

**Files that can't be read.** Empty files, header-only files, one-column files, binary files and
Excel files renamed to .csv are rejected with "This file couldn't be read: <reason>. How to fix: <tip>."
Files over 50 MB or 250,000 rows are rejected too. Nothing is stored from a rejected file.

**Plan prices.** Many exports (like ClubReady's) have no prices. The owner sets a monthly price per
plan under **Gym Setup > Plan prices**, by typing them in or uploading a CSV with `Plan` and
`Monthly Price` columns. A price CSV dropped in with the other files on the Upload page is saved too.
A member's own price wins; otherwise their plan's price is used. Revenue at
risk = monthly price x 12. In the table the owner can change a price, add a plan in the empty bottom
row, or delete a row, then click **Save prices**. Open flags get the new revenue at risk right away.
Every price change is written to the activity log.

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
automatically ("Used saved mapping"). The owner can delete saved mappings on the **Gym Setup** page.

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

## How flagging works
When the owner clicks **Run report** (on Upload CSVs after importing, or at the top of At-Risk Members) the
app does two things, then writes the explanations (see AI explanations).

**1. Builds a profile of each member: what is normal for them.** "Today" is the date of the newest
check-in, so older uploads work any day. The **baseline** is the 8 weeks before the **last 3 weeks**.
If a kind of data wasn't uploaded, its measures stay empty. They're never guessed.

| Measure | What it means |
|---------|---------------|
| Baseline / recent visits per week | Average visits a week in the baseline, and in the last 3 weeks |
| Visits last week, weekly counts | The last 11 weeks, week by week (the chart on Member Detail) |
| Days since last visit, longest gap | How long since they came, and the longest gap in the baseline |
| Usual days | Weekdays with at least 25% of their visits, like "Mon, Wed, Fri" |
| Usual time | The median check-in hour, shown as a window like "6-8 AM" |
| Time consistency | Share of visits within 90 minutes of their usual time |
| Usual-day visits | How often they came on their usual days in the last 3 weeks, vs a normal 3 weeks |
| Trend | Whether the last 6 weeks are rising, steady or falling |
| Tenure, visits in first 14 days | How long they've been a member (from the members file, or their first check-in) |
| Classes | Classes attended before and recently, favorite class, regular class (3+ times in the baseline), no-shows, late cancels, attendance rate |
| Purchases (not dues) | Purchases and spend a month before and recently, top category (PT, food/drink, retail, other), something they buy regularly, last purchase |
| Membership | Plan, monthly price (theirs or the plan's), whether it renews, status, declined payments in 30 days |

Members without 4 weeks of history before the last 3 weeks have no baseline yet.

**2. Checks 8 rules.** Each rule that fires adds a signal with the numbers behind it.

| Rule | Flags a member when |
|------|---------------------|
| Gone silent | They came at least once a week and haven't visited for 14 days (21 if they came under twice a week) |
| Declining regular | They came at least once a week, and the last 3 weeks are at or below half of that, at least 1 visit a week fewer |
| New, no routine | They joined 14 days to 6 weeks ago with fewer than 2 visits in their first 14 days |
| Steady slide | Weekly visits fell 3 weeks in a row and last week was at or below 70% of their baseline |
| Routine break | They usually come at the same time (60%+ of visits), but came on at most 1 of their usual days in 3 weeks, or most recent visits were 3+ hours off |
| Payment problem | A declined payment in the last 30 days |
| Class drop-off | They skipped their regular class for 3 weeks, or had 2+ no-shows or late cancels |
| Spending stop | Something they bought 3+ times in the baseline hasn't been bought for 4 weeks, or monthly spend halved |

Rules about visit trends (gone silent, declining, steady slide, routine break) need 11 weeks of check-ins. With
less, they're skipped and the page says "need 11 weeks of check-ins, have N".

**Severity.** Each member gets one flag that combines all their signals:

| Severity | When |
|----------|------|
| High | Gone silent; or declining regular plus any other signal; or a payment problem plus a visit signal |
| Medium | Declining regular alone; new with no routine; or 2 or more of the other signals |
| Low | Any one of the other signals alone |

The reason is 2 sentences, using only real numbers: what changed (from the main signal) and why to check in
now, for example *"Went from about 3.5 to 1 visit a week. They were a steady regular, so a quick hello
could catch a problem early."* The other signals are listed on Member Detail.
Revenue at risk is the monthly price x 12 (blank when the price is unknown). The At-Risk list is sorted by
severity, then revenue at risk, then the biggest drop in visits.

**Keeping the noise down.**
- Only active members on a plan that renews are flagged (not class packs or $0 plans).
- A member never gets two open flags: new signals are added to the open one, and its severity only goes up.
- After a flag is dismissed, the member isn't flagged again for 28 days, unless a High signal appears.
- An open flag closes as **Re-engaged** when the member is back to 75% of their baseline in each of the last
  2 weeks and no rule fires any more, or as **Canceled** when their status becomes canceled or inactive.
- A member whose first check-in is in the first 2 weeks of the data isn't treated as new (they may be older).
- Every run is written to the activity log ("Flagging run: N new, M updated").

The rule thresholds are shown read-only under **Gym Setup**. Changing one means re-running the tests
(`tests/test_flagging.py::test_answer_key` scores flagging on the ClubReady files against the
answer key: at least 85% recall, at most 15% false flags, the list in under 5 seconds) first. The latest results are in
[docs/validation_results.md](docs/validation_results.md).

## AI explanations
The owner chooses AI for each report: **Upload -> Import files -> Run report -> AI on or off** in the
pop-up (the toggle starts on; it's off and greyed out when no key is set). The choice is for that run only,
never a saved setting, and each run is logged ("Report run (AI on) by owner"). With AI on, Gemini rewrites
the reason for every open **High** or **Medium** flag as 2 sentences (up to 30 words each), and picks a
suggested next step (Call this week, Say hello at their usual time, Send a check-in text from staff phone, or
Needs owner, which means use **Escalate**). With AI off, or no key, Gemini isn't called and the template
sentences are used. Members already explained with the same numbers are skipped, so re-running the report
from At-Risk Members doesn't use up the AI limit. **Gym Setup > Flagging rules** says whether a key is set.

**How the AI works**
1. Rules in Python find members whose visits dropped.
2. Only numbers and signal names are sent to Gemini; never names, IDs or contact details.
3. Gemini writes 2 sentences: what changed and why to check in.
4. A checker confirms the numbers match, the length is right and there's no personal info or promises;
   discount/freeze ideas become "Needs owner".
5. If anything fails, a template sentence is used instead.
6. Answers are saved so the same member isn't sent again unless their numbers change.

Every card shows the 2 sentences, then one grey line: **Next step: ... | Source: AI** (or Template). The template has the same shape (what changed + why check in), so cards look the
same either way.

**What is sent.** Only the severity, the signal names and the numbers each rule used (visits a week before
and now, days since last visit, usual days and time, regular class, no-shows, declined payments, spend,
the recurring purchase). Never names, member IDs, barcodes, emails, phones, prices, revenue, assigned staff
or notes. Flags are numbered 1, 2, 3 in each request, never by their ID. The free tier of Gemini may use
inputs to improve Google's products, which is why only numbers are sent, and only synthetic test data
should be used with it.

**The request.** A `POST` to
`https://generativelanguage.googleapis.com/v1beta/models/{LLM_MODEL}:generateContent` with the key in the
`x-goog-api-key` header, temperature 0.2, JSON answers, a 180-second timeout and up to 20 flags per request.

**Pacing for the free limit** (constants at the top of `backend/explain.py`): 20 members per request
(`BATCH_SIZE`), at most 5 requests per run (`MAX_REQUESTS_PER_RUN`, so 100 members), sent one at a time with
6 seconds between them (`SECONDS_BETWEEN_REQUESTS`). High members go first (biggest revenue at risk first),
then Medium; Low is never sent. Members already explained with the same numbers are skipped, so a re-run only
sends what changed. Whoever doesn't fit keeps the template and is sent on the next run.

**When Gemini says no:** a 429 that asks to wait 30 seconds or less (`Retry-After`, or "retry in N s") is
retried once after that wait; a timeout or 5xx is retried once after 5 seconds; a used-up daily quota stops
at once. When a run stops early the report says how many were written and how many wait for the next run.

**The checker (C6).** An answer is rejected, and the template kept, if it isn't exactly 2 sentences of at
most 30 words each, if any number isn't in that member's facts (rounding to a whole number is fine, so
"about 4" is fine for 3.62, and "two weeks" counts as 2), if it contains an email, phone number, link or the
member's name, or if it promises anything (free, refund, guarantee, % off...). Each rejection is logged
with the check that failed, never the text.
**Owner topics:** sentences about a discount, freeze, pause, price or deal are rejected ("owner topic"), so
staff never see the AI suggest them, and the template is kept. A suggested step about them becomes
"Needs owner" (those are the owner's decision).

**It always works.** No key, or AI off, means no request is made. A timeout, an error or bad JSON stops the
calls for that run: the rest use templates, flagging still finishes, and they're tried again on the next
run. If the daily limit is hit (`HTTP 429`) the report says "Daily AI limit reached, so template sentences
were used for the rest." Each run adds one line to the activity log, like "AI explanations: 12
written, 2 used template (1 rejected by checker, 1 policy overrides, 0 failed calls)".

**No locked database.** The flags are read and the connection is closed before Gemini is asked; each
batch's answers are saved with a new, short connection. Every connection waits up to 30 seconds for
another one to finish writing (and the database uses WAL), so a slow Gemini answer never locks other pages.

## Secrets
`.streamlit/secrets.toml` is in `.gitignore`, so the keys never reach GitHub.
```toml
DB_KEY = "..."            # required: make one with the command below, and keep it safe
GEMINI_API_KEY = "..."    # optional: without it, template sentences are used
LLM_MODEL = "gemini-flash-latest"
```
Make a DB_KEY with:
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
Deployed on Streamlit Community Cloud, paste the same lines under the app's **Settings > Secrets**.
Losing DB_KEY makes the saved names, barcodes and notes unreadable (delete `retention.db` and import again).

## Security
- **Encrypted** (Fernet, with DB_KEY): member names, barcodes and every note in `flag_history`. They are
  encrypted before saving and decrypted only in the backend's SQL (`encrypt()` / `decrypt()` registered in
  `database.get_connection()`). `member_id` stays plain because it's the internal key that joins the tables.
- **Hashed:** passwords (bcrypt). Barcodes also get an HMAC-SHA256 (`members.barcode_hash`, keyed from
  DB_KEY) so an upload can still match a check-in's barcode to its member without decrypting every row.
- **Never stored:** email, phone and date of birth columns are dropped when a file is read.
- **Never shown or logged:** DB_KEY and the Gemini key (read only from `st.secrets`), password hashes,
  encrypted values and tracebacks. The activity log names members by flag number, never by name, and
  never copies note text. Gemini errors are logged by status code or type only (like `HTTP 429`).
- **Missing key:** without DB_KEY the app shows "Encryption key missing: add DB_KEY to secrets" and stops.
- **Roles:** staff never see revenue, prices, Upload CSVs, Gym Setup, Owner Review, other staff's
  follow-ups or the activity log. Every owner page checks the role itself, so a typed URL is refused
  (and logged), and the backend refuses status changes staff aren't allowed to make.
- **Sent to Gemini:** only numbers and signal names (see [AI explanations](#ai-explanations)).

## Following up on flags
New flags start unassigned. On **Owner Review** the owner assigns each one to a staff member (one at a
time in the table, or all unassigned ones at once) and sees each staff member's workload. Staff then
work through **My Follow-ups**. The owner's **All Follow-ups** page shows everyone's. Both use the same
four tabs, each ordered by severity, then revenue at risk (unknown last):

| Tab | Statuses in it |
|---|---|
| To do | New, Confirmed |
| Contacted | Contacted (staff talked to the member) |
| Escalated | Escalated (waiting for the owner to decide) |
| Done | Dismissed, or closed as Re-engaged or Canceled |

**The app never contacts members**: staff call or talk to them outside the app and record it with
**Update status** on the card (or on Member Detail). Only these moves are allowed (`ALLOWED_MOVES` in
`backend/actions.py`). Anything else is refused by the backend and written to the activity log.

| From | Can go to |
|---|---|
| New | Confirmed, Dismissed (reason) |
| Confirmed | Contacted (how + a note), Escalated (request + a note), Dismissed (reason) |
| Contacted | Contacted again, Escalated, Re-engaged, Canceled |
| Escalated | Contacted, only when the owner approves or declines |

A dismissed member isn't flagged again for 28 days unless they become High. Every change, and every note
added on Member Detail, adds a row to `flag_history` (who, when, how, reason, request, decision, note) and
a line to the activity log.

## Demo
1. Run the app and log in as **owner** / owner123.
2. Open **Upload CSVs** and click **ClubReady (Main build)** (or upload `tests/test_files/01_clubready/`
   by hand: `plan_prices.csv` with `2026-08/`, **Import files**, then each later month).
3. After the November import click **Run report**, choose AI on or off, and click **Run**. The
   **Flagged** number shows how many members are at risk. (To run it again later, use **Run report**
   at the top of At-Risk Members.)
4. Open **At-Risk Members**: High flags are at the top, biggest revenue first.
5. Click a High member's row: read why they were flagged, their visits before vs now and the weekly
   visits chart on the Visits tab.
6. Open **Owner Review**, go to **Assign** and click **Give all ... unassigned follow-ups to staff**.
7. Log out and log in as **staff** / staff123. The menu only has Dashboard, My Follow-ups, Member Detail
   and Help. On **My Follow-ups**, click **Update status** on the first member, pick **Confirm** and Save.
   Then pick **Contacted**, Phone call, write a note and Save: they move to the **Contacted** tab.
   On another member pick **Escalate** and ask for a Freeze.
8. Log back in as the owner. **Owner Review** shows the freeze request under **Escalated**:
   approve it. **Gym Setup > Activity log** lists the uploads, the flagging runs and each follow-up.

## Known limitations
- Members can't be added by hand: they come from uploaded CSVs
- A member marked Re-engaged who still matches a rule is flagged again on the next upload
- A new flag for a member isn't given to the staff member who had their last one: the owner assigns it again
- Staff accounts can be added but not removed, and passwords can't be changed from the app yet

Import limits:
- A column where every date could be either way round (like 05/03/2026) is read month-first (US style).
- When check-ins only have a barcode, the app tells the owner it matched by barcode; it doesn't ask
  them to pick a column interactively.
- The column-mapping form handles one kind of data per file. Files that combine several kinds
  need recognizable headers.
- Members created from a check-in file without names show their member ID as their name until a members file is uploaded.
- Mindbody-style visit types aren't split into class bookings: every visit counts as a check-in.
- A column that mixes date styles (11/04/2026 and 2026-11-05) is read without a warning.
