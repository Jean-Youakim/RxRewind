"""Purchase orders: create a PO with its lines, view it, change its status."""
from datetime import date

import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from ..auth import login_required
from ..stock_defaults import cost_for, medicine_defaults
from ..db import execute, friendly_error, query, query_one, run, transaction
from ..utils import integer, text

bp = Blueprint("purchase_orders", __name__, url_prefix="/purchase-orders")

STATUSES = ["draft", "sent", "received", "cancelled"]


@bp.route("")
@login_required
def index():
    status = request.args.get("status", "")
    supplier_id = request.args.get("supplier_id", type=int)
    sql = (
        "SELECT po.po_id, po.order_date, po.expected_date, po.status, s.name AS supplier, "
        "       e.full_name AS created_by, "
        "       COUNT(pl.line_no) AS line_count, "
        "       COALESCE(SUM(pl.qty_ordered * pl.unit_cost), 0) AS total_cost "
        "FROM PURCHASE_ORDER po "
        "JOIN SUPPLIER s ON s.supplier_id = po.supplier_id "
        "JOIN EMPLOYEE e ON e.employee_id = po.employee_id "
        "LEFT JOIN PO_LINE pl ON pl.po_id = po.po_id "
        "WHERE (%s = '' OR po.status = %s) "
        "  AND (%s IS NULL OR po.supplier_id = %s) "
        "GROUP BY po.po_id, po.order_date, po.expected_date, po.status, s.name, e.full_name "
        "ORDER BY po.order_date DESC, po.po_id DESC"
    )
    orders = query(sql, (status, status, supplier_id, supplier_id))
    return render_template("purchase_orders/list.html", orders=orders, status=status,
                           statuses=STATUSES)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        medicine_ids = request.form.getlist("medicine_id")
        qtys = request.form.getlist("qty_ordered")
        costs = request.form.getlist("unit_cost")
        lines = [(m, q, c) for m, q, c in zip(medicine_ids, qtys, costs) if m]
        chosen = [m for m, _, _ in lines]
        if not lines:
            flash("Add at least one medicine line.", "warning")
        elif len(set(chosen)) != len(chosen):
            flash("The same medicine is on two lines: put the whole quantity on one line.", "warning")
        elif any(not q.strip().isdigit() or int(q) < 1 for _, q, _ in lines):
            flash("Enter a quantity of at least 1 for every medicine.", "warning")
        elif not integer(request.form, "supplier_id"):
            flash("Choose the supplier.", "warning")
        elif request.form.get("status", "draft") not in ("draft", "sent"):
            flash("A new order is either a draft or sent.", "warning")
        else:
            try:
                defaults = medicine_defaults()
                supplier_id = integer(request.form, "supplier_id")
                with transaction() as cur:
                    run(cur,
                        "INSERT INTO PURCHASE_ORDER (order_date, expected_date, status, supplier_id, employee_id) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (text(request.form, "order_date"), text(request.form, "expected_date"),
                         request.form.get("status", "draft"), integer(request.form, "supplier_id"),
                         session["employee_id"]))
                    po_id = cur.lastrowid
                    for line_no, (medicine_id, qty, cost) in enumerate(lines, start=1):
                        if not cost:  # no cost typed: what we last paid this supplier
                            cost = cost_for(defaults, int(medicine_id), supplier_id)
                        run(cur,
                            "INSERT INTO PO_LINE (po_id, line_no, medicine_id, qty_ordered, unit_cost) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (po_id, line_no, medicine_id, qty or None, cost or None))
                flash(f"Purchase order #{po_id} created.", "success")
                return redirect(url_for("purchase_orders.detail", po_id=po_id))
            except pymysql.MySQLError as e:
                flash(friendly_error(e), "danger")
    suppliers = query("SELECT supplier_id, name FROM SUPPLIER ORDER BY name")
    medicines = query(
        "SELECT m.medicine_id, m.name, m.strength, s.sellable_stock, m.reorder_level, s.below_reorder "
        "FROM MEDICINE m JOIN V_STOCK_BY_MEDICINE s ON s.medicine_id = m.medicine_id "
        "ORDER BY s.below_reorder DESC, m.name"
    )
    return render_template("purchase_orders/new.html", suppliers=suppliers, medicines=medicines,
                           today=date.today().isoformat(), form=request.form,
                           defaults=medicine_defaults())


@bp.route("/<int:po_id>")
@login_required
def detail(po_id):
    po = query_one(
        "SELECT po.*, s.name AS supplier, e.full_name AS created_by "
        "FROM PURCHASE_ORDER po "
        "JOIN SUPPLIER s ON s.supplier_id = po.supplier_id "
        "JOIN EMPLOYEE e ON e.employee_id = po.employee_id "
        "WHERE po.po_id = %s",
        (po_id,),
    )
    if not po:
        abort(404)
    lines = query(
        "SELECT pl.line_no, pl.medicine_id, m.name AS medicine, pl.qty_ordered, pl.unit_cost, "
        "       pl.qty_ordered * pl.unit_cost AS line_cost, "
        "       COALESCE(SUM(b.qty_received), 0) AS qty_received "
        "FROM PO_LINE pl "
        "JOIN MEDICINE m ON m.medicine_id = pl.medicine_id "
        "LEFT JOIN BATCH b ON b.po_id = pl.po_id AND b.po_line_no = pl.line_no "
        "WHERE pl.po_id = %s "
        "GROUP BY pl.line_no, pl.medicine_id, m.name, pl.qty_ordered, pl.unit_cost "
        "ORDER BY pl.line_no",
        (po_id,),
    )
    # lot numbers received against each line, joined into "lot1, lot2"
    lots = {}
    for b in query("SELECT po_line_no, lot_number FROM BATCH WHERE po_id = %s ORDER BY batch_id",
                   (po_id,)):
        lots.setdefault(b["po_line_no"], []).append(b["lot_number"])
    for line in lines:
        line["lots"] = ", ".join(lots.get(line["line_no"], [])) or None
    return render_template("purchase_orders/detail.html", po=po, lines=lines, statuses=STATUSES)


@bp.route("/<int:po_id>/status", methods=["POST"])
@login_required
def change_status(po_id):
    """draft <-> sent, or cancel. 'received' is set only by receiving the stock, and a
    received or cancelled order is final. An order with stock received cannot be cancelled."""
    new_status = request.form.get("status")
    po = query_one("SELECT status, "
                   "       (SELECT COUNT(*) FROM BATCH b WHERE b.po_id = po.po_id) AS batches "
                   "FROM PURCHASE_ORDER po WHERE po.po_id = %s", (po_id,))
    if not po:
        abort(404)
    if po["status"] in ("received", "cancelled"):
        flash(f"This order is {po['status']}: its status can no longer change.", "warning")
    elif new_status == "received":
        flash("An order becomes received automatically once all its stock is received "
              "(Stock > Receive stock).", "warning")
    elif new_status == "cancelled" and po["batches"]:
        flash("Stock has already been received on this order, so it cannot be cancelled.", "warning")
    elif new_status not in ("draft", "sent", "cancelled"):
        flash("That status is not allowed.", "warning")
    else:
        try:
            execute("UPDATE PURCHASE_ORDER SET status = %s WHERE po_id = %s", (new_status, po_id))
            flash("Status updated.", "success")
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return redirect(url_for("purchase_orders.detail", po_id=po_id))
