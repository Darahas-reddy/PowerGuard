import hmac
from functools import wraps
import click
from flask import Blueprint, session, redirect, url_for, request, render_template, flash, abort, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from database.db_connection import query, db

bp = Blueprint("auth", __name__, cli_group=None)

def audit(action):
    query("INSERT INTO audit_logs(admin_id, action) VALUES(%s,%s)", (session.get("uid"), action))

def login_required(role=None):
    def wrap(view):
        @wraps(view)
        def inner(*a, **k):
            if "uid" not in session:
                return redirect(url_for("auth.login"))
            # deleted accounts and changed passwords end every other session
            user = query("SELECT role, password_hash FROM admin WHERE id=%s", (session["uid"],))
            if not user or session.get("stamp") != user[0]["password_hash"][-20:]:
                session.clear()
                return redirect(url_for("auth.login"))
            session["role"] = user[0]["role"]
            if role and session["role"] != role:
                abort(403)
            return view(*a, **k)
        return inner
    return wrap

@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = request.form.get("username", "")[:64]
        # keyed per username and address, and hashed so that typed text is never stored
        key = hmac.new(current_app.config["SECRET_KEY"].encode(), f"{name.lower()}|{request.remote_addr}".encode(), "sha256")
        failed = f"Failed sign-in {key.hexdigest()[:32]}"
        recent = query("SELECT COUNT(*) n FROM audit_logs WHERE action=%s AND created_at > NOW() - INTERVAL 15 MINUTE", (failed,))
        if recent[0]["n"] >= 5:
            flash("Too many failed attempts. Try again in 15 minutes.")
            return render_template("login.html"), 429
        rows = query("SELECT * FROM admin WHERE username=%s", (name,))
        if rows and check_password_hash(rows[0]["password_hash"], request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(uid=rows[0]["id"], role=rows[0]["role"], stamp=rows[0]["password_hash"][-20:])
            audit("Signed in")
            db().commit()
            flash("Signed in.", "success")
            return redirect(url_for("main.dashboard"))
        audit(failed)
        db().commit()
        flash("Username or password is incorrect.")
    elif "uid" in session and query("SELECT 1 FROM admin WHERE id=%s AND RIGHT(password_hash,20)=%s", (session["uid"], session.get("stamp"))):
        return redirect(url_for("main.dashboard"))
    return render_template("login.html")

@bp.route("/account", methods=["GET", "POST"])
@login_required()
def account():
    if request.method == "POST":
        old, new, again = (request.form.get(k, "") for k in ("current", "new", "again"))
        stored = query("SELECT password_hash FROM admin WHERE id=%s", (session["uid"],))[0]["password_hash"]
        if not check_password_hash(stored, old):
            flash("Current password is incorrect.")
        elif len(new) < 10 or new != again:
            flash("The new password needs 10+ characters and both entries must match.")
        else:
            stored = generate_password_hash(new)
            query("UPDATE admin SET password_hash=%s WHERE id=%s", (stored, session["uid"]))
            session["stamp"] = stored[-20:]
            audit("Changed password")
            db().commit()
            flash("Password changed.", "success")
            return redirect(url_for("main.dashboard"))
    return render_template("account.html")

@bp.post("/logout")
def logout():
    session.clear()
    flash("Signed out.", "success")
    return redirect(url_for("auth.login"))

@bp.cli.command("create-admin")
@click.argument("username")
@click.password_option()
@click.option("--role", type=click.Choice(["admin", "viewer"]), default="admin")
def create_admin(username, password, role):
    if len(password) < 10:
        raise click.ClickException("Use at least 10 characters.")
    query("INSERT INTO admin(username,password_hash,role) VALUES(%s,%s,%s)",
          (username, generate_password_hash(password), role))
    db().commit()
    click.echo("Account created.")
