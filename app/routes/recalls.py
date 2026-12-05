"""Recalls: create (rules.create_recall also quarantines the batches), trace who
received the recalled units (view V_RECALL_TRACE), mark as resolved."""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from ..auth import login_required
from .. import rules
from ..db import RuleError, execute, friendly_error, query, query_one, transaction
from ..utils import text

bp = Blueprint("recalls", __name__, url_prefix="/recalls")


@bp.route("")
@login_required
def index():
    recalls = query(
        "SELECT r.recall_id, r.recall_date, r.reason, r.severity, r.status, r.source, "
        "       e.full_name AS created_by, "
        "       (SELECT COUNT(*) FROM RECALL_BATCH rb WHERE rb.recall_id = r.recall_id) AS batch_count, "
        "       (SELECT COUNT(DISTINCT t.patient_id) FROM V_RECALL_TRACE t "
        "        WHERE t.recall_id = r.recall_id) AS patient_count "
        "FROM RECALL r "
        "JOIN EMPLOYEE e ON e.employee_id = r.employee_id "
        "ORDER BY r.status = 'open' DESC, r.recall_date DESC, r.recall_id DESC"
    )
    return render_template("recalls/list.html", recalls=recalls)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        batch_ids = [int(b) for b in request.form.getlist("batch_id") if b.isdigit()]
        try:
            if not text(request.form, "reason"):
                raise RuleError("Enter the reason for the recall.")
            if request.form.get("severity") not in ("low", "medium", "high"):
                raise RuleError("Choose the severity.")
            with transaction() as cur:
                recall_id = rules.create_recall(
                    cur, text(request.form, "reason"), request.form.get("severity"),
                    text(request.form, "source"), session["employee_id"], batch_ids)
            flash(f"Recall #{recall_id} created. {len(batch_ids)} batch(es) are now quarantined "
                  "and can no longer be sold.", "success")
            return redirect(url_for("recalls.detail", recall_id=recall_id))
        except (pymysql.MySQLError, RuleError) as e:
            flash(friendly_error(e), "danger")

    medicine_id = request.args.get("medicine_id", type=int)
    lot = request.args.get("lot", "").strip()
    conditions, args = [], []
    if medicine_id:
        conditions.append("b.medicine_id = %s")
        args.append(medicine_id)
    if lot:
        conditions.append("b.lot_number = %s")
        args.append(lot)
    sql = (
        "SELECT b.batch_id, b.lot_number, m.name AS medicine, s.name AS supplier, b.expiry_date, "
        "       b.qty_received, b.qty_on_hand, b.is_quarantined, "
        "       COALESCE(SUM(slb.qty_drawn), 0) AS units_sold "
        "FROM BATCH b "
        "JOIN MEDICINE m ON m.medicine_id = b.medicine_id "
        "JOIN SUPPLIER s ON s.supplier_id = b.supplier_id "
        "LEFT JOIN SALE_LINE_BATCH slb ON slb.batch_id = b.batch_id "
    )
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += ("GROUP BY b.batch_id, b.lot_number, m.name, s.name, b.expiry_date, b.qty_received, "
            "         b.qty_on_hand, b.is_quarantined "
            "ORDER BY m.name, b.expiry_date")
    batches = query(sql, args)
    medicines = query("SELECT medicine_id, name FROM MEDICINE ORDER BY name")
    return render_template("recalls/new.html", batches=batches, medicines=medicines,
                           medicine_id=medicine_id, lot=lot)


@bp.route("/<int:recall_id>")
@login_required
def detail(recall_id):
    recall = query_one(
        "SELECT r.*, e.full_name AS created_by "
        "FROM RECALL r JOIN EMPLOYEE e ON e.employee_id = r.employee_id "
        "WHERE r.recall_id = %s",
        (recall_id,),
    )
    if not recall:
        abort(404)
    batches = query(
        "SELECT b.batch_id, b.lot_number, m.name AS medicine, b.expiry_date, b.qty_received, "
        "       b.qty_on_hand, b.is_quarantined "
        "FROM RECALL_BATCH rb "
        "JOIN BATCH b ON b.batch_id = rb.batch_id "
        "JOIN MEDICINE m ON m.medicine_id = b.medicine_id "
        "WHERE rb.recall_id = %s "
        "ORDER BY m.name",
        (recall_id,),
    )
    contacts = query(
        "SELECT patient_id, patient_name, patient_phone, "
        "       SUM(qty_drawn) AS units, MAX(sale_datetime) AS last_purchase "
        "FROM V_RECALL_TRACE "
        "WHERE recall_id = %s AND patient_id IS NOT NULL "
        "GROUP BY patient_id, patient_name, patient_phone "
        "ORDER BY patient_name",
        (recall_id,),
    )
    trace = query(
        "SELECT sale_id, sale_datetime, patient_name, patient_phone, medicine, lot_number, qty_drawn "
        "FROM V_RECALL_TRACE "
        "WHERE recall_id = %s "
        "ORDER BY sale_datetime DESC",
        (recall_id,),
    )
    anonymous_units = sum(t["qty_drawn"] for t in trace if not t["patient_name"])
    # what each patient received, e.g. "Panadol 500mg (lot PND-2405A)", once per lot
    items = {}
    for t in query("SELECT DISTINCT patient_id, medicine, lot_number FROM V_RECALL_TRACE "
                   "WHERE recall_id = %s AND patient_id IS NOT NULL "
                   "ORDER BY medicine, lot_number", (recall_id,)):
        items.setdefault(t["patient_id"], []).append(f"{t['medicine']} (lot {t['lot_number']})")
    for c in contacts:
        c["received_items"] = ", ".join(items.get(c["patient_id"], []))
    return render_template("recalls/detail.html", recall=recall, batches=batches,
                           contacts=contacts, trace=trace, anonymous_units=anonymous_units)


@bp.route("/<int:recall_id>/resolve", methods=["POST"])
@login_required
def resolve(recall_id):
    if execute("UPDATE RECALL SET status = 'resolved' WHERE recall_id = %s AND status = 'open'",
               (recall_id,)):
        flash(f"Recall #{recall_id} marked as resolved. The batches stay quarantined.", "success")
    else:
        flash(f"Recall #{recall_id} was not open, nothing changed.", "warning")
    return redirect(url_for("recalls.detail", recall_id=recall_id))
