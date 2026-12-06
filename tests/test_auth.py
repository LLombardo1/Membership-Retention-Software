from backend import auth


def test_passwords_are_stored_as_bcrypt_hashes(empty_db):
    for username, password in [("staff", "staff123"), ("owner", "owner123")]:
        stored = auth.get_user(username)["password_hash"]
        assert stored != password
        assert stored.startswith("$2")
        assert auth.check_password(password, stored)


def test_right_password_logs_in(empty_db):
    assert auth.check_login("staff", "staff123")["role"] == "Staff"
    assert auth.check_login("owner", "owner123")["role"] == "Owner"


def test_wrong_password_or_unknown_user_fails(empty_db):
    assert auth.check_login("staff", "wrong") is None
    assert auth.check_login("owner", "staff123") is None
    assert auth.check_login("nobody", "staff123") is None
    assert auth.check_login("", "") is None
    assert auth.check_login("staff", "x" * 100) is None


def test_owner_can_add_staff_accounts(empty_db):
    assert auth.add_staff("Jo.Smith", "password1") is None
    assert auth.check_login("jo.smith", "password1")["role"] == "Staff"
    assert "already" in auth.add_staff("jo.smith", "password2")
    assert "8 to 72" in auth.add_staff("samuel", "short")
    assert "Usernames" in auth.add_staff("a b", "password1")
    assert auth.list_staff() == ["jo.smith", "staff"]
