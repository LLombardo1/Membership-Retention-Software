"""Passwords and logging in."""

import bcrypt

from backend.database import execute, fetch_one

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


def check_login(username, password):
    """Return the user if the username and password are right, otherwise None."""
    user = get_user(username)
    if user and check_password(password, user["password_hash"]):
        return user
    return None
