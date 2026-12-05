"""Member Retention Advisor: Flask application factory."""

import os

from flask import Flask, g, jsonify, redirect, render_template, url_for

from . import db


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        # Override SECRET_KEY with an environment variable anywhere other than your own machine.
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.path.join(app.instance_path, "retention.sqlite"),
    )
    if test_config is not None:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    db.init_app(app)

    # First run: create the database with demo data so the app works straight away.
    if not os.path.exists(app.config["DATABASE"]):
        with app.app_context():
            db.init_db()

    from . import auth, owner, staff

    app.register_blueprint(auth.bp)
    app.register_blueprint(staff.bp)
    app.register_blueprint(owner.bp)

    @app.route("/")
    def index():
        if g.user is None:
            return redirect(url_for("auth.login"))
        if g.user["role"] == "owner":
            return redirect(url_for("owner.escalations"))
        return redirect(url_for("staff.flags"))

    @app.route("/health")
    def health():
        """Simple check that the server and database respond."""
        db.get_db().execute("SELECT 1").fetchone()
        return jsonify(status="ok")

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, message="You do not have access to this page."), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="That page does not exist."), 404

    return app
