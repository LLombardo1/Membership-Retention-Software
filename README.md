# Member Retention Advisor

Helps gym owners spot members likely to cancel and track staff follow-up.

## Links
- Live app: TODO
- Repo: https://github.com/LLombardo1/Membership-Retention-Software
- Demo: [DEMO.md](DEMO.md)

## Architecture
- `pages/` contains the Streamlit screens.
- `backend/` handles imports, member profiles, flags, access, and follow-ups.
- SQLite stores app data in `retention.db`; member names, barcodes, and notes are encrypted.
- Gemini can write flag explanations. Saved explanations are reused; template sentences are the fallback.

## Prerequisites
- Python 3.11 or newer
- `pip`

## Setup
```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Configuration
```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```
Set these values in `.streamlit/secrets.toml`:

```toml
DB_KEY = "your-generated-fernet-key"
GEMINI_API_KEY = ""
# LLM_MODEL = "gemini-3.5-flash-lite"
```

`DB_KEY` is required. Generate it with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`GEMINI_API_KEY` and `LLM_MODEL` are optional. The app runs without a Gemini key and uses template explanations.

For Streamlit Community Cloud, add the same settings under **App settings > Secrets**.

## Run
```bash
streamlit run app.py
```

Demo logins:
- Owner: `Owner(Demo)` / `123`
- Staff: `Staff(Demo)` / `123`

## Tests
```bash
python -m pytest
```

Sample flagging validation results are in [docs/validation_results.md](docs/validation_results.md).

## Sample data
ClubReady files are in `tests/test_files/01_clubready/`. In the app, log in as the owner, open **Upload CSVs**, click **ClubReady (Main build)**, then click **Run report** and **Run**. The button loads the plan prices and monthly files for you.

## Known limitations
- Each deployment is set up for one gym.
- Streamlit Community Cloud's local database can reset when the app restarts. Load the sample again from **Upload CSVs**.
- Gemini has a free daily request limit. Template explanations are used when the limit is reached.
- Member records are added through CSV imports; sample data is provided for demos.

## License and contributing
- License: [LICENSE](LICENSE)
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)
