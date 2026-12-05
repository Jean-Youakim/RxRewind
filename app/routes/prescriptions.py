"""Prescriptions: a header (patient, doctor, dates, status) with one or more lines
(medicine, quantity per fill, refills). Listed per line with remaining fills.

Fills allowed = 1 (first fill) + refills_allowed. Fills used = sale lines that
reference the prescription line (view V_RX_LINE_FILLS). rules.add_sale_line()
enforces the limit at sale time.
"""
from datetime import date, timedelta

import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import login_required
from ..db import execute, friendly_error, query, run, transaction
from ..utils import integer, text

bp = Blueprint("prescriptions", __name__, url_prefix="/prescriptions")


@bp.route("")
@login_required
def index():
    patient_id = request.args.get("patient_id", type=int)
    prescription_id = request.args.get("prescription_id", type=int)
    status = request.args.get("status", "")
    conditions, args = [], []
    if patient_id:
        conditions.append("f.patient_id = %s")
        args.append(patient_id)
    if prescription_id:
        conditions.append("f.prescription_id = %s")
        args.append(prescription_id)
    if status == "usable":
        conditions.append("f.status = 'active' AND f.expiry_date >= CURDATE() AND f.fills_left > 0")
    sql = (
        "SELECT f.prescription_id, f.line_no, f.issue_date, f.expiry_date, f.status, "
        "       f.dosage_instructions, f.qty_prescribed, f.refills_allowed, f.fills_allowed, "
        "       f.fills_used, f.fills_left, f.expiry_date < CURDATE() AS is_expired, "
        "       pt.patient_id, pt.full_name AS patient, d.full_name AS doctor, m.name AS medicine "
        "FROM V_RX_LINE_FILLS f "
        "JOIN PATIENT pt ON pt.patient_id = f.patient_id "
        "JOIN DOCTOR d ON d.doctor_id = f.doctor_id "
        "JOIN MEDICINE m ON m.medicine_id = f.medicine_id "
    )
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY pt.full_name, f.issue_date DESC, f.prescription_id, f.line_no"
    rows = query(sql, args)
    patients = query("SELECT patient_id, full_name FROM PATIENT ORDER BY full_name")
    return render_template("prescriptions/list.html", rows=rows, patients=patients,
                           patient_id=patient_id, status=status)


LINE_ROWS = 3   # empty line rows shown on the form


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    form = request.form if request.method == "POST" else request.args
    if request.method == "POST":
        lines = [l for l in zip(form.getlist("medicine_id"), form.getlist("qty_prescribed"),
                                form.getlist("refills_allowed"), form.getlist("dosage_instructions"))
                 if l[0]]
        chosen = [l[0] for l in lines]
        issue, expiry = text(form, "issue_date"), text(form, "expiry_date")
        if not lines:
            flash("Add at least one medicine.", "warning")
        elif len(set(chosen)) != len(chosen):
            flash("The same medicine is on two lines: use one line per medicine.", "warning")
        elif not integer(form, "patient_id") or not integer(form, "doctor_id"):
            flash("Choose the patient and the doctor.", "warning")
        elif any(not l[1].strip().isdigit() or int(l[1]) < 1 for l in lines):
            flash("Enter a quantity of at least 1 for every medicine.", "warning")
        elif any(l[2].strip() and not l[2].strip().isdigit() for l in lines):
            flash("Refills must be a whole number, 0 or more.", "warning")
        elif not issue or not expiry:
            flash("Enter the issue date and the expiry date.", "warning")
        elif issue > date.today().isoformat():
            flash("The issue date cannot be in the future.", "warning")
        elif issue <= expiry < date.today().isoformat():
            flash("This prescription has already expired, so it could never be filled.", "warning")
        else:
            try:
                with transaction() as cur:
                    run(cur,
                        "INSERT INTO PRESCRIPTION (issue_date, expiry_date, status, patient_id, doctor_id) "
                        "VALUES (%s, %s, 'active', %s, %s)",
                        (text(form, "issue_date"), text(form, "expiry_date"),
                         integer(form, "patient_id"), integer(form, "doctor_id")))
                    prescription_id = cur.lastrowid
                    for line_no, (medicine_id, qty, refills, dosage) in enumerate(lines, start=1):
                        run(cur,
                            "INSERT INTO PRESCRIPTION_LINE (prescription_id, line_no, medicine_id, "
                            "       qty_prescribed, dosage_instructions, refills_allowed) "
                            "VALUES (%s, %s, %s, %s, %s, %s)",
                            (prescription_id, line_no, medicine_id, qty or None,
                             dosage.strip() or None, refills or 0))
                flash(f"Prescription #{prescription_id} saved with {len(lines)} line(s).", "success")
                return redirect(url_for("prescriptions.index", patient_id=integer(form, "patient_id")))
            except pymysql.MySQLError as e:
                flash(friendly_error(e), "danger")
    patients = query("SELECT patient_id, full_name FROM PATIENT ORDER BY full_name")
    doctors = query("SELECT doctor_id, full_name FROM DOCTOR ORDER BY full_name")
    medicines = query(
        "SELECT medicine_id, name, strength, requires_prescription FROM MEDICINE "
        "ORDER BY requires_prescription DESC, name"
    )
    today = date.today()
    return render_template("prescriptions/new.html", form=form, patients=patients,
                           doctors=doctors, medicines=medicines, today=today.isoformat(),
                           default_expiry=(today + timedelta(days=90)).isoformat(),
                           line_rows=LINE_ROWS)


@bp.route("/<int:prescription_id>/cancel", methods=["POST"])
@login_required
def cancel(prescription_id):
    if execute("UPDATE PRESCRIPTION SET status = 'cancelled' "
               "WHERE prescription_id = %s AND status = 'active'", (prescription_id,)):
        flash(f"Prescription #{prescription_id} cancelled (all its lines).", "success")
    else:
        flash(f"Prescription #{prescription_id} was not active, nothing changed.", "warning")
    return redirect(request.referrer or url_for("prescriptions.index"))
