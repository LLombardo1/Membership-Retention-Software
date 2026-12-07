# Contributing

## Set up
Follow [Setup in README](README.md#setup).

## Branches
Start from an updated `main`. Name branches `feature/short-name` or `fix/short-name`.

## Tests
Run this before a pull request:

```bash
python -m pytest -q
```

Add or update tests when behavior changes.

## Code style
I use plain Python and short functions. I add comments only to explain why a rule or decision exists. Page code belongs in `pages/`. Database and app logic belongs in `backend/`.

## Data and secrets
Do not commit `.streamlit/secrets.toml`, `retention.db`, real member data, or real member data in tests. Use the synthetic files in `tests/test_files/`.

## Report a bug
Open a GitHub issue. Include steps to reproduce it, what happened, and what you expected. Remove names, contact details, secrets, and private data from logs or screenshots.
