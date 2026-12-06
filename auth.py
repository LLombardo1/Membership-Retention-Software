# auth.py
# Password hashing and login checks using bcrypt.

import bcrypt

import db


def hash_password(password):
    """Turn a plain password into a bcrypt hash (a string we can store)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(password, password_hash):
    """True if the plain password matches the stored hash."""
    data = password.encode("utf-8")
    # bcrypt only supports up to 72 bytes; anything longer can't be a real password here
    if len(data) > 72:
        return False
    return bcrypt.checkpw(data, password_hash.encode("utf-8"))


def check_login(username, password):
    """Return the user (as a dict) if the username and password are right, otherwise None."""
    user = db.get_user(username)
    if user is None:
        return None
    if not check_password(password, user["password_hash"]):
        return None
    return user
