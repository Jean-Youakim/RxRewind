"""Batches (stock on the shelves) and receiving new stock (rules.receive_batch)."""
from datetime import date

import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import login_required
from .. import rules
from ..stock_defaults import cost_for, medicine_defaults
from ..db import RuleError, friendly_error, query, query_one, transaction
from ..utils import decimal, integer, iso_date, text

bp = Blueprint("batches", __name__, url_prefix="/batches")


@bp.route("")
@login_required
def index():
    medicine_id = request.args.get("medicine_id", type=int)
    expiring_before = iso_date(request.args.get("expiring_before"))
    quarantined = request.args.get("quarantined", "")
    in_stock = request.args.get("in_stock", "")

    conditions, args = [], []
    if medicine_id:
        conditions.append("b.medicine_id = %s")
        args.append(medicine_id)
    if expiring_before:
        conditions.append("b.expiry_date < %s")
        args.append(expiring_before)
    if quarantined == "yes":
        conditions.append("b.is_quarantined = TRUE")
    elif quarantined == "no":
        conditions.append("b.is_quarantined = FALSE")
    if in_stock:
        conditions.append("b.qty_on_hand > 0")

    sql = (
        "SELECT b.batch_id, b.lot_number, m.name AS medicine, s.name AS supplier, b.received_date, "
        "       b.expiry_date, b.qty_received, b.qty_on_hand, b.unit_cost, b.is_quarantined, "
        "       b.po_id, b.po_line_no, "
        "       b.expiry_date <= CURDATE() AS is_expired, "
        "       DATEDIFF(b.expiry_date, CURDATE()) <= 60 AS expiring_soon "
        "FROM BATCH b "
        "JOIN MEDICINE m ON m.medicine_id = b.medicine_id "
        "JOIN SUPPLIER s ON s.supplier_id = b.supplier_id "
    )
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY b.expiry_date, b.batch_id"
    batches = query(sql, args)
    medicines = query("SELECT medicine_id, name FROM MEDICINE ORDER BY name")
    return render_template("batches/list.html", batches=batches, medicines=medicines,
                           f={"medicine_id": medicine_id, "expiring_before": expiring_before,
                              "quarantined": quarantined, "in_stock": in_stock})


def parse_po_line(value):
    """'4:2' -> (4, 2); anything else -> None."""
    parts = (value or "").split(":")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        return int(parts[0]), int(parts[1])
    return None


@bp.route("/receive", methods=["GET", "POST"])
@login_required
def receive():
    selected = request.values.get("po_line", "")
    po_ref = parse_po_line(selected)
    if selected and not po_ref:
        selected = ""
    if request.method == "POST":
        po_id, line_no = po_ref or (None, None)
        unit_cost = decimal(request.form, "unit_cost")
        if unit_cost is None and po_id:
            line = query_one("SELECT unit_cost FROM PO_LINE WHERE po_id = %s AND line_no = %s",
                             (po_id, line_no))
            unit_cost = line["unit_cost"] if line else None
        if unit_cost is None and not po_id:
            # no cost typed: what we last paid this supplier for this medicine
            unit_cost = cost_for(medicine_defaults(), integer(request.form, "medicine_id"),
                                 integer(request.form, "supplier_id"))
        try:
            with transaction() as cur:
                batch_id = rules.receive_batch(
                    cur,
                    None if po_id else integer(request.form, "medicine_id"),
                    None if po_id else integer(request.form, "supplier_id"),
                    text(request.form, "lot_number"), text(request.form, "received_date"),
                    text(request.form, "expiry_date"), integer(request.form, "qty_received"),
                    unit_cost, po_id, line_no)
            message = f"Batch #{batch_id} received and added to stock."
            if po_id:
                po = query_one("SELECT status FROM PURCHASE_ORDER WHERE po_id = %s", (po_id,))
                if po["status"] == "received":
                    message += f" Purchase order #{po_id} is now fully received."
            flash(message, "success")
            return redirect(url_for("batches.index", in_stock=1))
        except (pymysql.MySQLError, RuleError) as e:
            flash(friendly_error(e), "danger")

    po_lines = query(
        "SELECT pl.po_id, pl.line_no, pl.medicine_id, m.name AS medicine, s.name AS supplier, "
        "       pl.qty_ordered, pl.unit_cost, "
        "       (SELECT COALESCE(SUM(b.qty_received), 0) FROM BATCH b "
        "        WHERE b.po_id = pl.po_id AND b.po_line_no = pl.line_no) AS qty_received "
        "FROM PO_LINE pl "
        "JOIN PURCHASE_ORDER po ON po.po_id = pl.po_id "
        "JOIN MEDICINE m ON m.medicine_id = pl.medicine_id "
        "JOIN SUPPLIER s ON s.supplier_id = po.supplier_id "
        "WHERE (po.status IN ('draft', 'sent') "
        "       AND pl.qty_ordered > (SELECT COALESCE(SUM(b.qty_received), 0) FROM BATCH b "
        "                             WHERE b.po_id = pl.po_id AND b.po_line_no = pl.line_no)) "
        "   OR (pl.po_id = %s AND pl.line_no = %s) "
        "ORDER BY pl.po_id, pl.line_no",
        po_ref or (None, None),
    )
    medicines = query("SELECT medicine_id, name FROM MEDICINE ORDER BY name")
    suppliers = query("SELECT supplier_id, name FROM SUPPLIER ORDER BY name")
    return render_template("batches/receive.html", po_lines=po_lines, medicines=medicines,
                           suppliers=suppliers, selected=selected, form=request.form,
                           today=date.today().isoformat(), defaults=medicine_defaults())
