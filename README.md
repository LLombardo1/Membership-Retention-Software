# Member Retention Advisor

I built this app to help gym owners spot members likely to cancel and track staff follow-up.

## Links
- Live app: https://mrp-prototype.streamlit.app/
- GitHub: https://github.com/LLombardo1/Membership-Retention-Software
- Demo: [DEMO.md](DEMO.md)

## Problem
Gyms often learn a member is leaving only when the member cancels. I built this app to show changes in visits sooner and help staff record follow-up.

## Architecture
I use Streamlit pages for the owner and staff screens. Python modules in `backend/` import data, build profiles, and apply eight flag rules. SQLite stores app data; member names, barcodes, and notes are encrypted. Gemini can write explanations from a rule and visit statistics. The app uses saved or template text when AI is unavailable.

![Application architecture](docs/architecture.png)

This image shows the app's data flow.

![Follow-up states](docs/state.png)

This image shows follow-up statuses. **Assigned** is an owner view, not a status.

## Prerequisites
Python 3.12 and `pip`.

## Setup
On Mac:

```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python3.12 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Configuration
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`. Set `DB_KEY` to a generated Fernet key. `GEMINI_API_KEY` and `LLM_MODEL` are optional. Without a Gemini key, the app uses template sentences. Do not commit `secrets.toml`.

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

## Run
Activate `venv`, then run:

```bash
streamlit run app.py
```

Demo accounts:

| Role | Username | Password |
|---|---|---|
| Owner | Owner(Demo) | 123 |
| Staff | Staff(Demo) | 123 |

## Test
Run the test suite with:

```bash
python -m pytest -q
```

The tests cover CSV imports, eight flag rules, AI checks and fallbacks, roles, follow-ups, and page flows. I keep ClubReady sample validation results in [docs/validation_results.md](docs/validation_results.md).

## Sample data
`tests/test_files/` contains synthetic CSV data. The ClubReady-style sample is in `tests/test_files/01_clubready/`. It is only for testing. Do not upload real member data to the public demo.

## How to evaluate
1. Click **Log in as Owner (Demo)**.
2. Open **Upload CSVs** and click **ClubReady (Main build)**.
3. Click **Run report**, then **Run**.
4. The sample produces 102 flags: 29 High, 44 Medium, and 29 Low.

	![Report results](docs/screenshots/06-report-done.png)

5. Open **At-Risk Members** and click **Open** on a member.

	![At-Risk Members](docs/screenshots/07-at-risk-members.png)

	![Member AI explanation](docs/screenshots/10-member-ai-explanation.png)

See [DEMO.md](DEMO.md) for the full walkthrough.

## Project structure
```text
app.py                 Streamlit entry point
pages/                 Login, dashboard, members, uploads, follow-ups, settings
backend/               Imports, database, profiles, flags, explanations, actions
tests/                 Tests, helpers, synthetic CSVs, answer key
docs/                  Diagrams and validation results
```

## How AI was used
### What AI helped with
I used AI as an assistant while I led the work. I used it to help draw the architecture and state diagrams, to build the sample test files filled with gym data and planted at-risk members, to organize and run the tests, and to help write and fix code from my prompts. I decided what to build, reviewed every change, ran the app and the tests after each one, and committed the code myself. I rejected or changed some AI suggestions, such as the first Flask version and storing member emails and phone numbers. The app also uses Gemini to write the two-sentence explanation for each flag, but the flagging itself is done by fixed rules in Python.

### What I reviewed or changed
I reviewed, tested, and committed the project code. I changed two follow-up steps after trying them:
- I changed assignment from saving on selection to requiring **Save assignment**.
- I changed navigation so saving an action opens the member's next status view.

### How it was checked
I ran `python -m pytest -q`; all 180 tests passed. I checked the ClubReady sample against the answer key.

## Known limitations
- Streamlit Community Cloud stores SQLite locally. The database can reset on restart. There is no hosted database.
- The bundled data is synthetic. The importer is tailored to ClubReady-style files, though it also reads other formats.
- Each deployment is set up for one gym.
- Gemini has a free daily limit of 50 requests. It receives rule names and visit statistics, not names or member IDs.
- The public demo uses shared Owner and Staff accounts. Do not upload real member data.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
This project uses the [MIT License](LICENSE).
