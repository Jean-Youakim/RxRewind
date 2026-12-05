"""Login / logout and the two access decorators (any logged-in user, owner only)."""
from functools import wraps

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from .db import query_one

bp = Blueprint("auth", __name__)


def still_allowed():
    """True while the logged-in employee is still active. Re-reads the role, so a
    deactivation or a role change by the owner applies at once, not at the next login."""
    if not session.get("employee_id"):
        return False
    emp = query_one("SELECT role, is_active FROM EMPLOYEE WHERE employee_id = %s",
                    (session["employee_id"],))
    if not emp or not emp["is_active"]:
        session.clear()
        flash("Your account is no longer active.", "warning")
        return False
    session["role"] = emp["role"]
    return True


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not still_allowed():
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def owner_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not still_allowed():
            return redirect(url_for("auth.login", next=request.path))
        if session.get("role") != "owner":
            flash("Only the owner can open that page.", "warning")
            return redirect(url_for("dashboard.index"))
        return view(*args, **kwargs)
    return wrapped


def is_owner():
    return session.get("role") == "owner"


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        emp = query_one(
            "SELECT employee_id, full_name, password_hash, role "
            "FROM EMPLOYEE WHERE username = %s AND is_active = TRUE",
            (username,),
        )
        if emp and check_password_hash(emp["password_hash"], password):
            session.clear()
            session["employee_id"] = emp["employee_id"]
            session["full_name"] = emp["full_name"]
            session["role"] = emp["role"]
            next_url = request.args.get("next", "")
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("dashboard.index")
            return redirect(next_url)
        flash("Wrong username or password.", "danger")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
