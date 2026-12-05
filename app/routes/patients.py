"""Patients: simple CRUD with search."""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..auth import login_required
from ..db import execute, friendly_error, query, query_one
from ..utils import like, text

bp = Blueprint("patients", __name__, url_prefix="/patients")

CFG = {
    "title": "Patients", "singular": "patient", "endpoint": "patients", "id_key": "patient_id",
    "columns": [("full_name", "Name"), ("phone", "Phone"), ("active_prescriptions", "Active prescriptions"),
                ("sale_count", "Purchases")],
    "fields": [("full_name", "Full name", True, 100), ("phone", "Phone", False, 30)],
    "row_links": [("Prescriptions", "/prescriptions?patient_id="), ("Purchases", "/sales?patient_id=")],
}


@bp.route("")
@login_required
def index():
    q = request.args.get("q", "").strip()
    rows = query(
        "SELECT p.patient_id, p.full_name, p.phone, "
        "       (SELECT COUNT(*) FROM PRESCRIPTION pr "
        "        WHERE pr.patient_id = p.patient_id AND pr.status = 'active' "
        "          AND pr.expiry_date >= CURDATE()) AS active_prescriptions, "
        "       (SELECT COUNT(*) FROM SALE s WHERE s.patient_id = p.patient_id) AS sale_count "
        "FROM PATIENT p "
        "WHERE p.full_name LIKE %s OR p.phone LIKE %s "
        "ORDER BY p.full_name",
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
            execute("INSERT INTO PATIENT (full_name, phone) VALUES (%s, %s)",
                    (row["full_name"], row["phone"]))
            flash("Patient added.", "success")
            return redirect(url_for("patients.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=True)


@bp.route("/<int:row_id>/edit", methods=["GET", "POST"])
@login_required
def edit(row_id):
    row = query_one("SELECT * FROM PATIENT WHERE patient_id = %s", (row_id,))
    if not row:
        abort(404)
    if request.method == "POST":
        row = {"patient_id": row_id, "full_name": text(request.form, "full_name"),
               "phone": text(request.form, "phone")}
        try:
            execute("UPDATE PATIENT SET full_name = %s, phone = %s WHERE patient_id = %s",
                    (row["full_name"], row["phone"], row_id))
            flash("Patient saved.", "success")
            return redirect(url_for("patients.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=False)


@bp.route("/<int:row_id>/delete", methods=["POST"])
@login_required
def delete(row_id):
    try:
        execute("DELETE FROM PATIENT WHERE patient_id = %s", (row_id,))
        flash("Patient deleted.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("patients.index"))
