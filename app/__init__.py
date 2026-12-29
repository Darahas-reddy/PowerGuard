import secrets
from datetime import date
from flask import Flask, abort, request, session, render_template
from config.settings import Config
from database import db_connection

def csrf_token():
    return session.setdefault("csrf", secrets.token_hex(32))

def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY in .env")
    def day(v, clock=False):
        if not v:
            return ""
        if isinstance(v, str):
            v = date.fromisoformat(v[:10])
        return v.strftime("%d %b %Y, %H:%M" if clock else "%d %b %Y")
    app.jinja_env.filters["day"] = day
    app.jinja_env.filters["short"] = lambda v: v if len(v) <= 12 else v[:8]
    app.teardown_appcontext(db_connection.close)
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.after_request
    def harden(response):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not session.get("csrf") or not secrets.compare_digest(sent.encode(), session["csrf"].encode()):
                abort(400)

    @app.errorhandler(db_connection.pymysql.MySQLError)
    def db_error(e):
        app.logger.exception("Database error")
        code = e.args[0] if e.args else None
        hints = {2003: "MySQL is not running. Start the MySQL service.", 1045: "The database password in .env is wrong.",
                 1049: "The database does not exist.", 1146: "The tables have not been created."}
        hint = hints.get(code, "See the terminal for the full error.")
        return render_template("error.html", heading="Database unavailable",
                               detail=f"{hint} Run python setup_db.py, then restart the app. (Code {code})"), 500

    errors = {400: ("Form expired", "Go back, reload the page and try again."),
              403: ("Access denied", "Your account is not allowed to do this."),
              404: ("Page not found", "Check the address, or return to the dashboard."),
              405: ("Action not allowed", "Use the buttons and links in the portal."),
              413: ("File too large", "The upload limit is 60 MB.")}
    for code, (heading, detail) in errors.items():
        app.register_error_handler(code, lambda e, h=heading, d=detail: (render_template("error.html", heading=h, detail=d), e.code))
    app.context_processor(lambda: {"year": date.today().year})

    from app.routes import auth, main, data, alerts, reports
    app.register_blueprint(reports.bp)
    app.register_blueprint(alerts.bp)
    app.register_blueprint(data.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    return app
