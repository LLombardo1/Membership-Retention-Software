# Member Retention Advisor

Helps gym owners spot members likely to cancel and track staff follow-up.

## Links
- Live app: https://mrp-prototype.streamlit.app/
- Repo: https://github.com/LLombardo1/Membership-Retention-Software
- Demo: [DEMO.md](DEMO.md)

## Architecture
- `pages/` contains the Streamlit screens.
- `backend/` handles imports, member profiles, flags, access, and follow-ups.
- SQLite stores app data in `retention.db`; member names, barcodes, and notes are encrypted.
- Gemini can write flag explanations. Saved explanations are reused; template sentences are the fallback.
- System flow: [docs/architecture.md](docs/architecture.md).

## Prerequisites
- macOS or Windows, Python 3.11 or newer, and `pip`.
- On Mac, check with `python3 --version` and `python3 -m pip --version`.
- On Windows, check with `py --version` and `py -m pip --version`. Install Python from [python.org](https://www.python.org/downloads/) if needed.

## Set up on Mac
```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

## Set up on Windows
Open PowerShell and run:

```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, allow scripts for this terminal with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again.

## Configuration
Create the settings file while in the project folder.

On Mac:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

On Windows PowerShell:

```powershell
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Open `.streamlit/secrets.toml` and set `DB_KEY` to a generated key. Leave `GEMINI_API_KEY` blank to run without AI.

Generate a `DB_KEY` in Terminal or PowerShell:

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

`GEMINI_API_KEY` and `LLM_MODEL` are optional. Add your Gemini API key to `.streamlit/secrets.toml` to enable AI explanations; otherwise the app uses template explanations.

For Streamlit Community Cloud, add the same settings under **App settings > Secrets**.

## Run on Mac
```bash
streamlit run app.py
```

Open the local address Streamlit prints, usually `http://localhost:8501`.

## Run on Windows
In PowerShell, start from the folder containing `Membership-Retention-Software`, then run:

```powershell
cd Membership-Retention-Software
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

Open the local address Streamlit prints, usually `http://localhost:8501`.

Demo logins:
- Owner: `Owner(Demo)` / `123`
- Staff: `Staff(Demo)` / `123`

## Use on iPhone or iPad
The app runs on the Mac and opens in a browser on iOS; it is not installed as a native iPhone or iPad app. The easiest option is to open the **Live app** link above in Safari.

To view your Mac's local copy, connect the Mac and iPhone or iPad to the same Wi-Fi network. Stop the local server with Control-C, then start it so other devices can reach it:

```bash
streamlit run app.py --server.address 0.0.0.0
```

In another Mac Terminal window, get the Mac's Wi-Fi address:

```bash
ipconfig getifaddr en0
```

On the iPhone or iPad, open Safari and go to `http://MAC-IP:8501`, replacing `MAC-IP` with the address printed by the command. This local address works only while the Mac server is running and both devices are on the same network.

## Tests
```bash
python -m pytest
```

Run this command from the project folder with the virtual environment activated. On Windows, use PowerShell and run `.\venv\Scripts\Activate.ps1` first.

Sample flagging validation results are in [docs/validation_results.md](docs/validation_results.md).

## Sample data
ClubReady files are in `tests/test_files/01_clubready/`. In the app, log in as the owner, open **Upload CSVs**, click **ClubReady (Main build)**, then click **Run report** and **Run**. The button loads the plan prices and monthly files for you.

## Known limitations
- Each deployment is set up for one gym.
- Streamlit Community Cloud's local database can reset when the app restarts. Load the sample again from **Upload CSVs**.
- Gemini has a free daily request limit. Template explanations are used when the limit is reached.
- Member records are added through CSV imports; sample data is provided for demos.

## How AI was used
### What AI helped with
TODO

### What I reviewed or changed
TODO

### How it was checked
TODO

## License and contributing
- License: [LICENSE](LICENSE)
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)
