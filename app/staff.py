"""C7 Staff Review Workspace: flag list, flag detail, members, and CSV import pages.

This is the initial UI only. Pages read from the database, but the flag actions and
CSV import are placeholders that will be built in later steps.
"""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import role_required
from .db import get_db

bp = Blueprint("staff", __name__, url_prefix="/staff")

# Record types the import page will accept, one CSV per type (design report, flow 1).
RECORD_TYPES = {
    "members": "Members",
    "checkins": "Check-ins",
    "class_bookings": "Class bookings",
    "purchases": "Purchases",
}


@bp.route("/flags")
@role_required("staff", "owner")
def flags():
    rows = get_db().execute(
        """SELECT f.*, m.name, m.plan
           FROM flags f JOIN members m ON m.id = f.member_id
           WHERE f.status != 'Dismissed'
           ORDER BY f.revenue_at_risk DESC, f.created_at"""
    ).fetchall()
    return render_template("staff/flags.html", flags=rows)


@bp.route("/flags/<int:flag_id>")
@role_required("staff", "owner")
def flag_detail(flag_id):
    db = get_db()
    flag = db.execute(
        """SELECT f.*, m.name, m.plan, m.monthly_price, m.join_date
           FROM flags f JOIN members m ON m.id = f.member_id
           WHERE f.id = ?""",
        (flag_id,),
    ).fetchone()
    if flag is None:
        abort(404)
    events = db.execute(
        """SELECT e.*, u.display_name FROM flag_events e JOIN users u ON u.id = e.user_id
           WHERE e.flag_id = ? ORDER BY e.happened_at DESC""",
        (flag_id,),
    ).fetchall()
    return render_template("staff/flag_detail.html", flag=flag, events=events)


@bp.route("/flags/<int:flag_id>/action", methods=("POST",))
@role_required("staff", "owner")
def flag_action(flag_id):
    # Placeholder: the status rules (confirm, dismiss, contact, escalate) come in a later step.
    flash("Flag actions are not built yet. This button is a placeholder.", "info")
    return redirect(url_for("staff.flag_detail", flag_id=flag_id))


@bp.route("/members")
@role_required("staff", "owner")
def members():
    rows = get_db().execute("SELECT * FROM members ORDER BY id").fetchall()
    return render_template("staff/members.html", members=rows)


@bp.route("/import", methods=("GET", "POST"))
@role_required("staff", "owner")
def import_data():
    if request.method == "POST":
        record_type = request.form.get("record_type")
        upload = request.files.get("file")
        if record_type not in RECORD_TYPES:
            flash("Choose a record type.", "error")
        elif upload is None or upload.filename == "":
            flash("Choose a CSV file to upload.", "error")
        elif not upload.filename.lower().endswith(".csv"):
            flash("Only .csv files are accepted.", "error")
        else:
            # Placeholder: validation and loading (C1) come in a later step.
            flash(f"Received {upload.filename}. CSV import is not built yet, so nothing was loaded.", "info")
        return redirect(url_for("staff.import_data"))

    history = get_db().execute(
        """SELECT i.*, u.display_name FROM imports i LEFT JOIN users u ON u.id = i.imported_by
           ORDER BY i.imported_at DESC"""
    ).fetchall()
    return render_template("staff/import.html", record_types=RECORD_TYPES, history=history)
