# Member Retention Advisor - CEN4010 Final Project
# Flask app that shows gym staff which members might be about to cancel.
# Right now this is just the basic UI and login. The real features
# (CSV import, finding at-risk members, flag actions) come next.

import os
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")
app.config["DATABASE"] = os.environ.get("DATABASE", "retention.db")


# ---------- database ----------

def get_db():
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row  # lets me use row["name"] instead of row[1]
    return conn


def init_db():
    """Create the tables and add some fake data to test with."""
    conn = get_db()
    with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:
        conn.executescript(f.read())

    # demo accounts
    conn.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                 ("staff", generate_password_hash("staff123"), "staff"))
    conn.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                 ("owner", generate_password_hash("owner123"), "owner"))

    # fake members: id, name, days since joining, plan, price
    members = [
        ("M0001", "Alex Rivera", 400, "Premium", 79.00),
        ("M0002", "Jordan Lee", 220, "Standard", 49.00),
        ("M0003", "Sam Patel", 25, "Standard", 49.00),
        ("M0004", "Casey Nguyen", 610, "Premium", 79.00),
        ("M0005", "Taylor Brooks", 150, "Basic", 29.00),
        ("M0006", "Morgan Diaz", 12, "Premium", 79.00),
    ]
    for m in members:
        join_date = (date.today() - timedelta(days=m[2])).isoformat()
        conn.execute("INSERT INTO members (id, name, join_date, plan, monthly_price) VALUES (?, ?, ?, ?, ?)",
                     (m[0], m[1], join_date, m[3], m[4]))

    # a few fake flags so the pages aren't empty
    # revenue at risk = monthly price x 12
    flags = [
        ("M0001", "Declining regular", "Visits dropped from about 4 per week to 1 per week over the last 3 weeks.", 79 * 12, "New", None),
        ("M0004", "Declining regular", "Visits dropped from about 3 per week to 1 per week and missed Tuesday spin class 3 weeks in a row.", 79 * 12, "Confirmed", None),
        ("M0006", "New member", "Joined 12 days ago and has only checked in once.", 79 * 12, "Escalated", "Freeze"),
        ("M0002", "Declining regular", "Visits dropped from about 2 per week to none over the last 3 weeks.", 49 * 12, "Contacted", None),
    ]
    for f in flags:
        conn.execute("""INSERT INTO flags (member_id, flag_type, reason, revenue_at_risk, status, request_type, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)""", (*f, date.today().isoformat()))

    conn.commit()
    conn.close()


def log_action(username, action):
    """Save an entry in the audit log."""
    conn = get_db()
    conn.execute("INSERT INTO audit_log (username, action, created_at) VALUES (?, ?, ?)",
                 (username, action, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()


# ---------- login checks ----------

def login_required(f):
    """Send people to the login page if they aren't logged in."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def owner_only(f):
    """Only the gym owner can see these pages."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        if session["role"] != "owner":
            log_action(session["username"], "blocked from " + request.path)
            abort(403)
        return f(*args, **kwargs)
    return wrapper


# ---------- login / logout ----------

@app.route("/")
def home():
    if "username" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("flags"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["username"] = user["username"]
            session["role"] = user["role"]
            log_action(username, "logged in")
            return redirect(url_for("flags"))

        log_action(username, "failed login")
        flash("Wrong username or password.")

    return render_template("login.html")


@app.route("/logout")
def logout():
    if "username" in session:
        log_action(session["username"], "logged out")
    session.clear()
    return redirect(url_for("login"))


# ---------- staff pages ----------

@app.route("/flags")
@login_required
def flags():
    conn = get_db()
    # highest revenue at risk goes first so staff call those members first
    rows = conn.execute("""SELECT flags.*, members.name, members.plan
                           FROM flags JOIN members ON flags.member_id = members.id
                           WHERE flags.status != 'Dismissed'
                           ORDER BY flags.revenue_at_risk DESC""").fetchall()
    conn.close()
    return render_template("flags.html", flags=rows)


@app.route("/flags/<int:flag_id>", methods=["GET", "POST"])
@login_required
def flag_detail(flag_id):
    if request.method == "POST":
        # TODO: actually change the status (confirm, contact, escalate, dismiss)
        flash("Flag actions are not done yet.")
        return redirect(url_for("flag_detail", flag_id=flag_id))

    conn = get_db()
    flag = conn.execute("""SELECT flags.*, members.name, members.plan, members.monthly_price, members.join_date
                           FROM flags JOIN members ON flags.member_id = members.id
                           WHERE flags.id = ?""", (flag_id,)).fetchone()
    conn.close()
    if flag is None:
        abort(404)
    return render_template("flag_detail.html", flag=flag)


@app.route("/members")
@login_required
def members():
    conn = get_db()
    rows = conn.execute("SELECT * FROM members ORDER BY id").fetchall()
    conn.close()
    return render_template("members.html", members=rows)


@app.route("/import", methods=["GET", "POST"])
@login_required
def import_csv():
    if request.method == "POST":
        file = request.files.get("file")
        if not file or file.filename == "":
            flash("Please choose a file.")
        elif not file.filename.endswith(".csv"):
            flash("The file has to be a .csv file.")
        else:
            # TODO: read the CSV, reject bad rows, and save the good ones
            flash("Got " + file.filename + " but importing is not done yet.")
        return redirect(url_for("import_csv"))
    return render_template("import.html")


# ---------- owner pages ----------

@app.route("/escalations", methods=["GET", "POST"])
@owner_only
def escalations():
    if request.method == "POST":
        # TODO: save the owner's approve/decline decision
        flash("Owner decisions are not done yet.")
        return redirect(url_for("escalations"))

    conn = get_db()
    rows = conn.execute("""SELECT flags.*, members.name
                           FROM flags JOIN members ON flags.member_id = members.id
                           WHERE flags.status = 'Escalated'""").fetchall()
    conn.close()
    return render_template("escalations.html", flags=rows)


@app.route("/summary")
@owner_only
def summary():
    conn = get_db()
    by_status = conn.execute("SELECT status, COUNT(*) AS total FROM flags GROUP BY status").fetchall()
    by_outcome = conn.execute("SELECT outcome, COUNT(*) AS total FROM flags GROUP BY outcome").fetchall()
    conn.close()
    return render_template("summary.html", by_status=by_status, by_outcome=by_outcome)


@app.route("/audit")
@owner_only
def audit():
    conn = get_db()
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100").fetchall()
    conn.close()
    return render_template("audit.html", entries=rows)


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", message="You don't have access to this page."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", message="Page not found."), 404


# make the database the first time the app runs
if not os.path.exists(app.config["DATABASE"]):
    init_db()

if __name__ == "__main__":
    app.run(debug=True)
