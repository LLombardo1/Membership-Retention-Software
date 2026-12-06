"""Passwords, logging in, and encrypting member data (names, barcodes, notes) with the DB_KEY secret."""

import hashlib
import hmac
import re

import bcrypt
import streamlit as st
from cryptography.fernet import Fernet, InvalidToken

from backend import database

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
    return database.fetch_one("SELECT * FROM users WHERE username = ?", (username,))


def create_default_users():
    for username, password, role in DEFAULT_USERS:
        if get_user(username) is None:
            database.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    (username, hash_password(password), role))


def list_users():
    return database.run_query("SELECT username AS Username, role AS Role, created_at AS Added FROM users ORDER BY role, username")


def list_staff():
    """Usernames the owner can assign follow-ups to."""
    return database.run_query("SELECT username FROM users WHERE role = 'Staff' ORDER BY username")["username"].tolist()


def add_staff(username, password):
    """Create a staff login. Returns an error message, or None if it worked."""
    username = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_.]{3,30}", username):
        return "Usernames are 3-30 letters, numbers, dots or underscores."
    if get_user(username):
        return f"There is already a user called {username}."
    if len(password or "") < 8 or len(password.encode("utf-8")) > 72:
        return "Passwords need 8 to 72 characters."
    database.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'Staff')",
            (username, hash_password(password)))
    return None


def check_login(username, password):
    """Return the user if the username and password are right, otherwise None."""
    user = get_user(username)
    if user and check_password(password, user["password_hash"]):
        return user
    return None


# ---------- encryption (the key only ever comes from st.secrets and is never shown or logged) ----------

def get_db_key():
    """The DB_KEY secret, or None if it's missing or not a valid Fernet key."""
    try:
        key = st.secrets["DB_KEY"]
        Fernet(key)
    except Exception:  # no secrets.toml, no DB_KEY in it, or not a real key
        return None
    return key


def need_key():
    key = get_db_key()
    if key is None:
        raise RuntimeError("Encryption key missing: add DB_KEY to secrets")
    return key


def encrypt(text):
    if text is None:
        return None
    return Fernet(need_key()).encrypt(str(text).encode("utf-8")).decode("utf-8")


def decrypt(token):
    if token is None:
        return None
    try:
        return Fernet(need_key()).decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        if str(token).startswith("gAAAAA"):  # encrypted, but with a different key
            raise RuntimeError("DB_KEY doesn't match this database")
        return token  # saved before encryption was added: it's still plain text


def hash_id(text):
    """HMAC-SHA256 of a barcode, so imports can still match it without storing it in the clear."""
    if text is None:
        return None
    return hmac.new(need_key().encode("utf-8"), str(text).encode("utf-8"), hashlib.sha256).hexdigest()
