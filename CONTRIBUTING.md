# Contributing

How to work on Member Retention Advisor.

## Setup on Mac
```bash
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

## Setup on Windows
Open PowerShell and run:

```powershell
git clone https://github.com/LLombardo1/Membership-Retention-Software.git
cd Membership-Retention-Software
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again.

## Configuration
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`. Set `DB_KEY` to a generated Fernet key. `GEMINI_API_KEY` is optional; without it, the app uses template explanations.

Generate a key with:

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

## Run
With the virtual environment activated, run this on either Mac or Windows:

```bash
streamlit run app.py
```

Demo logins: `Owner(Demo)` / `123` and `Staff(Demo)` / `123`.

## Running tests
On Mac:

```bash
source venv/bin/activate
python -m pytest
```

On Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
python -m pytest
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.
- Tests use a temporary database (the `empty_db` fixture in `tests/conftest.py`), so they never touch `retention.db`.
- Build any test CSVs as strings inside the test (`io.StringIO`). Don't add data files to the repo.
- Run the tests before every pull request. They must all pass.

## Branch and pull request steps
1. Update `main`: `git checkout main && git pull`
2. Make a branch: `git checkout -b feature/short-description` (or `fix/...`)
3. Make your change, add or update tests, and run `python -m pytest`.
4. Commit with a clear message: `git commit -m "Add purchase date check to importer"`
5. Push: `git push -u origin feature/short-description`
6. Open a pull request on GitHub into `main`. Say what changed and how you tested it.
7. Get one teammate to review before merging. Don't push straight to `main`.

## Where code goes
- **Screens** go in `pages/` and are added to the menu in `app.py`.
- **Anything that touches the database** goes in `backend/`. Pages call those functions and never write SQL.
- **New tables** go in `backend/schema.sql`.
- **Tests** for `backend/x.py` go in `tests/test_x.py`.

## Code style
- Plain Python functions with short comments. No classes or frameworks unless really needed.
- Follow PEP 8 (4-space indents, `snake_case` names). Keep lines under about 110 characters.
- Always use `?` or `:name` placeholders in SQL, never f-strings with user values.
- Only comment code that isn't obvious. Clear names beat comments.
- Pages only use built-in Streamlit widgets (no custom HTML or CSS).
- Never add fake or sample member data to the app or the repo.
- Never commit `retention.db`, `venv/`, or secrets (they're in `.gitignore`).
