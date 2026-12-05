"""Doctors: simple CRUD with search."""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..auth import login_required
from ..db import execute, friendly_error, query, query_one
from ..utils import like, text

bp = Blueprint("doctors", __name__, url_prefix="/doctors")

CFG = {
    "title": "Doctors", "singular": "doctor", "endpoint": "doctors", "id_key": "doctor_id",
    "columns": [("full_name", "Name"), ("phone", "Phone"), ("prescription_count", "Prescriptions written")],
    "fields": [("full_name", "Full name", True, 100), ("phone", "Phone", False, 30)],
    "row_links": [],
}


@bp.route("")
@login_required
def index():
    q = request.args.get("q", "").strip()
    rows = query(
        "SELECT d.doctor_id, d.full_name, d.phone, COUNT(pr.prescription_id) AS prescription_count "
        "FROM DOCTOR d "
        "LEFT JOIN PRESCRIPTION pr ON pr.doctor_id = d.doctor_id "
        "WHERE d.full_name LIKE %s OR d.phone LIKE %s "
        "GROUP BY d.doctor_id, d.full_name, d.phone "
        "ORDER BY d.full_name",
        (like(q), like(q)),
    )
    return render_template("people/list.html", cfg=CFG, rows=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    row = {}
    if request.method == "POST":
        row = {"full_name": text(request.form, "full_name"), "phone": text(request.form, "phone")}
        try:
            execute("INSERT INTO DOCTOR (full_name, phone) VALUES (%s, %s)",
                    (row["full_name"], row["phone"]))
            flash("Doctor added.", "success")
            return redirect(url_for("doctors.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=True)


@bp.route("/<int:row_id>/edit", methods=["GET", "POST"])
@login_required
def edit(row_id):
    row = query_one("SELECT * FROM DOCTOR WHERE doctor_id = %s", (row_id,))
    if not row:
        abort(404)
    if request.method == "POST":
        row = {"doctor_id": row_id, "full_name": text(request.form, "full_name"),
               "phone": text(request.form, "phone")}
        try:
            execute("UPDATE DOCTOR SET full_name = %s, phone = %s WHERE doctor_id = %s",
                    (row["full_name"], row["phone"], row_id))
            flash("Doctor saved.", "success")
            return redirect(url_for("doctors.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=False)


@bp.route("/<int:row_id>/delete", methods=["POST"])
@login_required
def delete(row_id):
    try:
        execute("DELETE FROM DOCTOR WHERE doctor_id = %s", (row_id,))
        flash("Doctor deleted.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("doctors.index"))
