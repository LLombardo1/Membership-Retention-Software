"""Passwords and logging in."""

import bcrypt

import re

from backend.database import execute, fetch_one, run_query

DEFAULT_USERS = [
    ("staff", "staff123", "Staff"),
    ("owner", "owner123", "Owner"),
]


def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(password, password_hash):
    password = password.encode("utf-8")
    if len(password) > 72:  # bcrypt can't check anything longer
        return False
    return bcrypt.checkpw(password, password_hash.encode("utf-8"))


def get_user(username):
    return fetch_one("SELECT * FROM users WHERE username = ?", (username,))


def create_default_users():
    for username, password, role in DEFAULT_USERS:
        if get_user(username) is None:
            execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    (username, hash_password(password), role))


def list_users():
    return run_query("SELECT username AS Username, role AS Role, created_at AS Added FROM users ORDER BY role, username")


def list_staff():
    """Usernames the owner can assign follow-ups to."""
    return run_query("SELECT username FROM users WHERE role = 'Staff' ORDER BY username")["username"].tolist()


def add_staff(username, password):
    """Create a staff login. Returns an error message, or None if it worked."""
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        return "Usernames are 3-30 letters, numbers, dots or underscores."
    if get_user(username):
        return f"There is already a user called {username}."
    if len(password or "") < 8 or len(password.encode("utf-8")) > 72:
        return "Passwords need 8 to 72 characters."
    execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'Staff')",
            (username, hash_password(password)))
    return None


def check_login(username, password):
    """Return the user if the username and password are right, otherwise None."""
    user = get_user(username)
    if user and check_password(password, user["password_hash"]):
        return user
    return None
