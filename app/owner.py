"""C8 Owner View and C9 audit log page (owner only)."""

from flask import Blueprint, flash, redirect, render_template, url_for

from .auth import role_required
from .db import get_db

bp = Blueprint("owner", __name__, url_prefix="/owner")


@bp.route("/escalations")
@role_required("owner")
def escalations():
    rows = get_db().execute(
        """SELECT f.*, m.name, m.plan FROM flags f JOIN members m ON m.id = f.member_id
           WHERE f.status = 'Escalated' ORDER BY f.revenue_at_risk DESC"""
    ).fetchall()
    return render_template("owner/escalations.html", flags=rows)


@bp.route("/escalations/<int:flag_id>/decide", methods=("POST",))
@role_required("owner")
def decide(flag_id):
    # Placeholder: approve/decline and the return to Contacted come in a later step.
    flash("Owner decisions are not built yet. This button is a placeholder.", "info")
    return redirect(url_for("owner.escalations"))


@bp.route("/summary")
@role_required("owner")
def summary():
    db = get_db()
    by_status = db.execute(
        "SELECT status, COUNT(*) AS n FROM flags GROUP BY status ORDER BY status"
    ).fetchall()
    by_outcome = db.execute(
        "SELECT outcome, COUNT(*) AS n FROM flags GROUP BY outcome ORDER BY outcome"
    ).fetchall()
    totals = db.execute(
        """SELECT COUNT(*) AS flags,
                  COALESCE(SUM(CASE WHEN status != 'Dismissed' THEN revenue_at_risk END), 0) AS revenue
           FROM flags"""
    ).fetchone()
    return render_template("owner/summary.html", by_status=by_status, by_outcome=by_outcome, totals=totals)


@bp.route("/audit")
@role_required("owner")
def audit():
    rows = get_db().execute(
        """SELECT a.*, u.display_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
           ORDER BY a.id DESC LIMIT 200"""
    ).fetchall()
    return render_template("owner/audit.html", entries=rows)
