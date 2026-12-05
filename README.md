# Member Retention Advisor

A CEN4010 final project prototype that helps independent gyms catch **silent churn**: members who keep paying but stop showing up, weeks before they cancel. Staff get a short list of at-risk members ranked by revenue at risk, each with a plain-language reason, and the owner sees escalated requests and how follow-up is working.

> **Status: initial UI.** The app runs end to end (login → pages → database), but the core features are still placeholders: CSV import, flag detection, flag status actions, and owner decisions. The pages show a small set of synthetic demo records so the flow can be clicked through.

## Architecture

A small full-stack web app with no build step and no JavaScript framework.

| Layer | Technology | Where |
| --- | --- | --- |
| Frontend | Server-rendered HTML (Jinja templates) and one CSS file | `app/templates/`, `app/static/style.css` |
| Backend | Python 3 + Flask, split into blueprints | `app/auth.py`, `app/staff.py`, `app/owner.py` |
| Database | SQLite through Python's built-in `sqlite3` | `app/schema.sql`, `app/db.py` |
| Tests | pytest with Flask's test client | `tests/` |

How a request flows: the browser requests a page → Flask checks the login and role (`auth.py`) → the view reads SQLite (`db.py`) → Jinja renders the HTML → every login, logout, and refused access is written to the audit log.

The modules map to the components in the design report:

| Design component | Code |
| --- | --- |
| C1 Import and Validation | `staff.import_data` (upload form; validation not built yet) |
| C2 Member Data Store | `schema.sql`, `db.py` |
| C3–C6 Patterns, flags, explanations | tables ready in `schema.sql`; logic not built yet |
| C7 Staff Review Workspace | `staff.py`, `templates/staff/` |
| C8 Owner View | `owner.py`, `templates/owner/` |
| C9 Access Control and Audit Log | `auth.py`, `audit_log` table, `/owner/audit` |

### Pages

| Page | URL | Who |
| --- | --- | --- |
| Log in | `/login` | everyone |
| Flagged members (ranked by revenue at risk) | `/staff/flags` | staff, owner |
| Flag detail with action buttons | `/staff/flags/<id>` | staff, owner |
| Members | `/staff/members` | staff, owner |
| Import weekly CSVs | `/staff/import` | staff, owner |
| Escalated requests | `/owner/escalations` | owner |
| Outcome summary | `/owner/summary` | owner |
| Audit log | `/owner/audit` | owner |
| Health check (JSON) | `/health` | everyone |

## Prerequisites

- Python 3.10 or newer
- Git

## Setup

```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
flask --app app run
```

Open http://127.0.0.1:5000 and log in with a demo account:

| Role | Username | Password |
| --- | --- | --- |
| Front Desk Staff | `staff` | `staff123` |
| Gym Owner | `owner` | `owner123` |

The SQLite database is created automatically at `instance/retention.sqlite` on first run, with the demo data. To start over:

```bash
flask --app app init-db          # reset with demo data
flask --app app init-db --empty  # reset with empty tables
```

### Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Signs the login session cookie. Set your own value anywhere other than your own machine. | `dev-only-change-me` |

## Test

```bash
python -m pytest
```

The tests check that every page loads for the right role, that logins and refused access are logged, that staff cannot open owner pages, and that the flag list is ranked by revenue at risk.

## Data

The prototype uses **synthetic data only**. No real member data should ever be loaded. The demo seed in `app/db.py` holds six made-up members and four flags; the synthetic data generator from the design report (a 500-member file with planted cases, a bad-row file, and a 2,000-member load file) is a later step.

## Known limitations

- CSV import, flag detection, flag status changes, and owner decisions are placeholders that show a message.
- The demo passwords are public and for local use only.
- Data is not yet encrypted at rest.
- The system never contacts members or changes the gym's own records, by design.

## License

MIT. See [LICENSE](LICENSE).
