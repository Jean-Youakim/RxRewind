"""Point of sale, sales list and receipt (with the batch/lot of every unit sold).

The cart lives in the Flask session as a list of {"medicine_id", "qty"}.
Checkout is ONE transaction: INSERT the SALE, then rules.add_sale_line() for each
item (prescription checks, price snapshot, FEFO draws), then COMMIT. If any rule
or constraint fails, the whole sale is rolled back.
"""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .. import rules
from ..db import RuleError, friendly_error, query, query_one, run, transaction
from ..auth import login_required
from ..utils import integer, iso_date, like, text

bp = Blueprint("sales", __name__, url_prefix="/sales")


def get_cart():
    return session.get("cart", [])


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


@bp.route("/new")
@login_required
def new():
    cart = get_cart()
    patient_id = session.get("cart_patient_id")
    q = request.args.get("q", "").strip()

    matches = []
    if q:
        matches = query(
            "SELECT m.medicine_id, m.name, m.brand, m.strength, cp.unit_price, m.requires_prescription, "
            "       s.sellable_stock "
            "FROM MEDICINE m "
            "JOIN V_STOCK_BY_MEDICINE s ON s.medicine_id = m.medicine_id "
            "LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id "
            "WHERE m.name LIKE %s OR m.brand LIKE %s OR m.barcode = %s "
            "ORDER BY m.name",
            (like(q), like(q), q),
        )

    lines, interactions, duplicates, prescriptions = [], [], [], {}
    ids = tuple(item["medicine_id"] for item in cart)
    if ids:
        rows = query(
            "SELECT m.medicine_id, m.name, m.strength, cp.unit_price, m.requires_prescription, "
            "       s.sellable_stock "
            "FROM MEDICINE m "
            "JOIN V_STOCK_BY_MEDICINE s ON s.medicine_id = m.medicine_id "
            "LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id "
            "WHERE m.medicine_id IN %s",
            (ids,),
        )
        by_id = {r["medicine_id"]: r for r in rows}
        for item in cart:
            med = by_id.get(item["medicine_id"])
            if med:
                lines.append(dict(med, qty=item["qty"], line_total=(med["unit_price"] or 0) * item["qty"]))

        if len(ids) > 1:
            interactions = query(
                "SELECT medicine_1, medicine_2, ingredient_1, ingredient_2, severity, description "
                "FROM V_MEDICINE_INTERACTION "
                "WHERE medicine_1_id IN %s AND medicine_2_id IN %s "
                "ORDER BY CASE severity WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 ELSE 3 END",
                (ids, ids),
            )
            duplicates = query(
                "SELECT medicine_1, medicine_2, ingredient "
                "FROM V_DUPLICATE_INGREDIENT "
                "WHERE medicine_1_id IN %s AND medicine_2_id IN %s",
                (ids, ids),
            )

        rx_ids = tuple(l["medicine_id"] for l in lines if l["requires_prescription"])
        if patient_id and rx_ids:
            # usable prescription lines of this patient for the Rx items in the cart
            usable = query(
                "SELECT f.prescription_id, f.line_no, f.medicine_id, f.issue_date, f.expiry_date, "
                "       f.qty_prescribed, f.fills_left, d.full_name AS doctor "
                "FROM V_RX_LINE_FILLS f "
                "JOIN DOCTOR d ON d.doctor_id = f.doctor_id "
                "WHERE f.patient_id = %s AND f.status = 'active' AND f.expiry_date >= CURDATE() "
                "  AND f.fills_left > 0 AND f.medicine_id IN %s "
                "ORDER BY f.expiry_date",
                (patient_id, rx_ids),
            )
            for p in usable:
                prescriptions.setdefault(p["medicine_id"], []).append(p)

    patients = query("SELECT patient_id, full_name, phone FROM PATIENT ORDER BY full_name")
    total = sum(l["line_total"] for l in lines)
    needs_patient = any(l["requires_prescription"] for l in lines) and not patient_id
    return render_template("sales/new.html", lines=lines, total=total, q=q, matches=matches,
                           qty=request.args.get("qty", 1, type=int), patients=patients,
                           patient_id=patient_id, interactions=interactions,
                           duplicates=duplicates, prescriptions=prescriptions,
                           needs_patient=needs_patient)


@bp.route("/cart/add", methods=["POST"])
@login_required
def cart_add():
    term = text(request.form, "term")
    qty = integer(request.form, "qty")
    if qty is None and not (request.form.get("qty") or "").strip():
        qty = 1                       # quantity left empty: one unit
    medicine_id = integer(request.form, "medicine_id")
    if qty is None or qty < 1:
        flash("Quantity must be at least 1.", "warning")
        return redirect(url_for("sales.new"))

    if not medicine_id and term:
        med = query_one("SELECT medicine_id FROM MEDICINE WHERE barcode = %s", (term,))
        if med:
            medicine_id = med["medicine_id"]
        else:
            found = query("SELECT medicine_id FROM MEDICINE WHERE name LIKE %s OR brand LIKE %s",
                          (like(term), like(term)))
            if len(found) == 1:
                medicine_id = found[0]["medicine_id"]
            elif not found:
                flash(f"No medicine found for \"{term}\".", "warning")
                return redirect(url_for("sales.new"))
            else:
                return redirect(url_for("sales.new", q=term, qty=qty))
    if not medicine_id:
        return redirect(url_for("sales.new"))
    if not query_one("SELECT medicine_id FROM MEDICINE WHERE medicine_id = %s", (medicine_id,)):
        flash("That medicine does not exist.", "warning")
        return redirect(url_for("sales.new"))

    cart = get_cart()
    for item in cart:
        if item["medicine_id"] == medicine_id:
            item["qty"] += qty
            break
    else:
        cart.append({"medicine_id": medicine_id, "qty": qty})
    save_cart(cart)
    return redirect(url_for("sales.new"))


@bp.route("/cart/update", methods=["POST"])
@login_required
def cart_update():
    medicine_id = integer(request.form, "medicine_id")
    qty = integer(request.form, "qty") or 0
    cart = [i for i in get_cart() if not (i["medicine_id"] == medicine_id and qty < 1)]
    for item in cart:
        if item["medicine_id"] == medicine_id:
            item["qty"] = qty
    save_cart(cart)
    return redirect(url_for("sales.new"))


@bp.route("/cart/patient", methods=["POST"])
@login_required
def cart_patient():
    session["cart_patient_id"] = integer(request.form, "patient_id")
    return redirect(url_for("sales.new"))


@bp.route("/cart/clear", methods=["POST"])
@login_required
def cart_clear():
    session.pop("cart", None)
    session.pop("cart_patient_id", None)
    return redirect(url_for("sales.new"))


@bp.route("/checkout", methods=["POST"])
@login_required
def checkout():
    cart = get_cart()
    patient_id = session.get("cart_patient_id")
    if not cart:
        flash("The cart is empty.", "warning")
        return redirect(url_for("sales.new"))
    if request.form.get("payment_method") not in ("cash", "card", "insurance"):
        flash("Choose how the customer pays.", "warning")
        return redirect(url_for("sales.new"))
    try:
        with transaction() as cur:
            run(cur,
                "INSERT INTO SALE (sale_datetime, payment_method, employee_id, patient_id) "
                "VALUES (NOW(), %s, %s, %s)",
                (request.form.get("payment_method"), session["employee_id"], patient_id))
            sale_id = cur.lastrowid
            for item in cart:
                # the picker sends "prescription_id:line_no" for prescription-only items
                rx_value = request.form.get(f"rx_{item['medicine_id']}", "")
                parts = rx_value.split(":")
                rx_ref = (tuple(int(x) for x in parts)
                          if len(parts) == 2 and all(x.isdigit() for x in parts) else None)
                rules.add_sale_line(cur, sale_id, patient_id, item["medicine_id"], item["qty"], rx_ref)
    except (pymysql.MySQLError, RuleError) as e:
        flash("Sale not completed, nothing was charged: " + friendly_error(e), "danger")
        return redirect(url_for("sales.new"))
    session.pop("cart", None)
    session.pop("cart_patient_id", None)
    flash(f"Sale #{sale_id} completed.", "success")
    return redirect(url_for("sales.detail", sale_id=sale_id))


@bp.route("")
@login_required
def index():
    patient_id = request.args.get("patient_id", type=int)
    date_from = iso_date(request.args.get("date_from"))
    date_to = iso_date(request.args.get("date_to"))
    conditions, args = [], []
    if patient_id:
        conditions.append("s.patient_id = %s")
        args.append(patient_id)
    if date_from:
        conditions.append("s.sale_datetime >= %s")
        args.append(date_from)
    if date_to:
        conditions.append("DATE(s.sale_datetime) <= %s")
        args.append(date_to)
    sql = (
        "SELECT s.sale_id, s.sale_datetime, s.payment_method, e.full_name AS cashier, "
        "       p.full_name AS patient, COUNT(sl.line_no) AS line_count, "
        "       COALESCE(SUM(sl.qty_sold * sl.unit_price), 0) AS total "
        "FROM SALE s "
        "JOIN EMPLOYEE e ON e.employee_id = s.employee_id "
        "LEFT JOIN PATIENT p ON p.patient_id = s.patient_id "
        "LEFT JOIN SALE_LINE sl ON sl.sale_id = s.sale_id "
    )
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += ("GROUP BY s.sale_id, s.sale_datetime, s.payment_method, e.full_name, p.full_name "
            "ORDER BY s.sale_datetime DESC "
            "LIMIT 200")
    sales = query(sql, args)
    patient = None
    if patient_id:
        patient = query_one("SELECT full_name FROM PATIENT WHERE patient_id = %s", (patient_id,))
    return render_template("sales/list.html", sales=sales, patient=patient,
                           f={"patient_id": patient_id or "", "date_from": date_from,
                              "date_to": date_to})


@bp.route("/<int:sale_id>")
@login_required
def detail(sale_id):
    sale = query_one(
        "SELECT s.sale_id, s.sale_datetime, s.payment_method, e.full_name AS cashier, "
        "       p.full_name AS patient, p.phone AS patient_phone "
        "FROM SALE s "
        "JOIN EMPLOYEE e ON e.employee_id = s.employee_id "
        "LEFT JOIN PATIENT p ON p.patient_id = s.patient_id "
        "WHERE s.sale_id = %s",
        (sale_id,),
    )
    if not sale:
        abort(404)
    lines = query(
        "SELECT sl.line_no, m.name AS medicine, m.strength, sl.qty_sold, sl.unit_price, "
        "       sl.qty_sold * sl.unit_price AS line_total, sl.prescription_id, sl.rx_line_no "
        "FROM SALE_LINE sl "
        "JOIN MEDICINE m ON m.medicine_id = sl.medicine_id "
        "WHERE sl.sale_id = %s "
        "ORDER BY sl.line_no",
        (sale_id,),
    )
    draws = query(
        "SELECT slb.line_no, b.batch_id, b.lot_number, b.expiry_date, slb.qty_drawn "
        "FROM SALE_LINE_BATCH slb "
        "JOIN BATCH b ON b.batch_id = slb.batch_id "
        "WHERE slb.sale_id = %s "
        "ORDER BY slb.line_no, b.expiry_date",
        (sale_id,),
    )
    draws_by_line = {}
    for d in draws:
        draws_by_line.setdefault(d["line_no"], []).append(d)
    total = sum(l["line_total"] for l in lines)
    return render_template("sales/detail.html", sale=sale, lines=lines, draws=draws_by_line,
                           total=total)
