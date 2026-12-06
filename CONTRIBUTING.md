# Contributing

How to work on Member Retention Advisor.

## Setup (Mac)
```bash
git clone <repo-url>
cd Membership-Retention-Software
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Log in with `owner` / `owner123` or `staff` / `staff123`.

## Running tests
```bash
source venv/bin/activate
python -m pytest
```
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
