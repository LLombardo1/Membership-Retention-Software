# Member Retention Advisor

CEN4010 Final Project by Luca Lombardo.

Gyms usually find out a member is leaving only when they cancel, but most members stop showing up weeks before that. This app is meant to help gym staff find members who are slowly dropping off so they can reach out before the member cancels. Staff see a list of at-risk members sorted by how much money the gym could lose, and the owner can see escalated requests (like a discount or a freeze) and a summary.

**Current status:** the basic website and login are done. The main features (importing CSV files, finding at-risk members, and changing a flag's status) are not built yet. The pages show some fake data so you can click through everything.

## Tech used

- **Python** and **Flask** for the backend
- **SQLite** for the database
- **HTML/CSS** with Flask's Jinja templates for the frontend
- **pytest** for testing

## Project files

```
app.py            all the Flask routes, login, and database code
schema.sql        the database tables
templates/        HTML pages
static/style.css  styling
tests/            pytest tests
```

## How to set it up

You need Python 3.10 or newer.

```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python -m venv venv
source venv/bin/activate        # on Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## How to run it

```bash
python app.py
```

Then open http://127.0.0.1:5000 in your browser.

The database (`retention.db`) gets created automatically the first time you run it. To reset it, just delete `retention.db` and run the app again.

### Demo logins

| Role  | Username | Password |
|-------|----------|----------|
| Staff | staff    | staff123 |
| Owner | owner    | owner123 |

Staff can see the flags, members, and import pages. The owner can see those plus escalations, the summary, and the audit log.

## How to run the tests

```bash
python -m pytest
```

## Data

This project only uses **fake (synthetic) data**. No real gym member data is used.

## Known limitations

- CSV import, flag detection, flag actions, and owner decisions are not done yet (the buttons just show a message).
- The demo passwords are only for testing on your own computer.
- The app never contacts members. Staff do that themselves.

## License

MIT, see [LICENSE](LICENSE).
