"""Employees (owner only): add, edit role/active flag, reset password.

Employees are deactivated, never deleted: their id is referenced by sales,
purchase orders, recalls and the price history.
"""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from ..auth import owner_required
from ..db import execute, friendly_error, query, query_one
from ..utils import checkbox, text

bp = Blueprint("employees", __name__, url_prefix="/employees")


@bp.route("")
@owner_required
def index():
    employees = query(
        "SELECT employee_id, full_name, username, role, hire_date, is_active "
        "FROM EMPLOYEE ORDER BY is_active DESC, full_name"
    )
    return render_template("employees.html", employees=employees, emp=None)


@bp.route("/new", methods=["POST"])
@owner_required
def new():
    password = request.form.get("password", "")
    if len(password) < 6:
        flash("The password must have at least 6 characters.", "warning")
        return redirect(url_for("employees.index"))
    try:
        execute(
            "INSERT INTO EMPLOYEE (full_name, username, password_hash, role, hire_date, is_active) "
            "VALUES (%s, %s, %s, %s, %s, TRUE)",
            (text(request.form, "full_name"), text(request.form, "username"),
             generate_password_hash(password), request.form.get("role"),
             text(request.form, "hire_date")),
        )
        flash("Employee added.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("employees.index"))


@bp.route("/<int:employee_id>/edit", methods=["GET", "POST"])
@owner_required
def edit(employee_id):
    emp = query_one(
        "SELECT employee_id, full_name, username, role, hire_date, is_active "
        "FROM EMPLOYEE WHERE employee_id = %s",
        (employee_id,),
    )
    if not emp:
        abort(404)
    if request.method == "POST":
        role = request.form.get("role")
        is_active = checkbox(request.form, "is_active")
        if employee_id == session["employee_id"] and (role != "owner" or not is_active):
            flash("You cannot remove your own owner access.", "warning")
            return redirect(url_for("employees.edit", employee_id=employee_id))
        try:
            execute(
                "UPDATE EMPLOYEE SET full_name = %s, role = %s, hire_date = %s, is_active = %s "
                "WHERE employee_id = %s",
                (text(request.form, "full_name"), role, text(request.form, "hire_date"),
                 is_active, employee_id),
            )
            password = request.form.get("password", "")
            if password:
                if len(password) < 6:
                    flash("Password not changed: it needs at least 6 characters.", "warning")
                else:
                    execute("UPDATE EMPLOYEE SET password_hash = %s WHERE employee_id = %s",
                            (generate_password_hash(password), employee_id))
            flash("Employee saved.", "success")
            return redirect(url_for("employees.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    employees = query(
        "SELECT employee_id, full_name, username, role, hire_date, is_active "
        "FROM EMPLOYEE ORDER BY is_active DESC, full_name"
    )
    return render_template("employees.html", employees=employees, emp=emp)
