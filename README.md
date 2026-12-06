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

| File | What it does |
|------|--------------|
| `app.py` | Login screen |
| `db.py` | Creates the tables and has every database helper function |
| `auth.py` | Password hashing and login checks |
| `common.py` | Shared page helpers (login check, sidebar, empty state) |
| `pages/` | One file per page, numbered in sidebar order |
| `tests/` | pytest tests |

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
- Member data will come **only from CSV uploads** (the Upload CSVs page).
- To start over, stop the app and delete `retention.db`. An empty one is rebuilt on the next run.
  The owner can also use **Clear data** on the Owner Summary page, which keeps the login accounts and the activity log.
- To use a different database file, set the `RETENTION_DB` environment variable,
  e.g. `RETENTION_DB=/path/to/other.db streamlit run app.py`.
- `*.db` files are in `.gitignore`, so the database is never committed.

## Known limitations
These parts show "Coming soon" for now:
- CSV import (files can be selected, but nothing is saved yet)
- Flagging rules and the pattern builder (no members get flagged yet)
- AI-written explanations for flags
- Flag actions on Member Detail (Confirm, Dismiss, Mark Contacted, Escalate)
- Approve / Decline on Owner Summary
- Saving Settings
- Add member
- There is no way to add users or change passwords from the app yet
