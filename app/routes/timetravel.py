"""Time travel: the price of a medicine on any past date, and a batch's stock on any past date.

"As of date D" means at the end of day D.
"""
from datetime import date

from flask import Blueprint, render_template, request

from ..auth import login_required
from ..db import query, query_one
from ..utils import iso_date

bp = Blueprint("timetravel", __name__, url_prefix="/time-travel")


@bp.route("")
@login_required
def index():
    today = date.today().isoformat()
    medicine_id = request.args.get("medicine_id", type=int)
    as_of = iso_date(request.args.get("as_of")) or today
    batch_id = request.args.get("batch_id", type=int)
    stock_date = iso_date(request.args.get("stock_date")) or today

    medicine = price = None
    history = []
    if medicine_id:
        medicine = query_one(
            "SELECT m.medicine_id, m.name, cp.unit_price "
            "FROM MEDICINE m LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id "
            "WHERE m.medicine_id = %s",
            (medicine_id,),
        )
        # the price in force on that date = the latest change made on or before it
        price = query_one(
            "SELECT h.unit_price, h.valid_from "
            "FROM MEDICINE_PRICE_HISTORY h "
            "WHERE h.medicine_id = %s "
            "  AND h.valid_from = (SELECT MAX(h2.valid_from) "
            "                      FROM MEDICINE_PRICE_HISTORY h2 "
            "                      WHERE h2.medicine_id = h.medicine_id "
            "                        AND DATE(h2.valid_from) <= %s)",
            (medicine_id, as_of),
        )
        history = query(
            "SELECT h.valid_from, h.unit_price, e.full_name AS changed_by "
            "FROM MEDICINE_PRICE_HISTORY h "
            "JOIN EMPLOYEE e ON e.employee_id = h.changed_by "
            "WHERE h.medicine_id = %s "
            "ORDER BY h.valid_from",
            (medicine_id,),
        )
        previous = None
        for h in history:              # change compared to the previous row
            h["previous_price"] = previous
            previous = h["unit_price"]

    batch = stock = None
    movements = []
    if batch_id:
        batch = query_one(
            "SELECT b.batch_id, b.lot_number, m.name AS medicine, b.received_date, b.expiry_date, "
            "       b.qty_received, b.qty_on_hand "
            "FROM BATCH b JOIN MEDICINE m ON m.medicine_id = b.medicine_id "
            "WHERE b.batch_id = %s",
            (batch_id,),
        )
        # quantity received minus everything drawn up to the end of that day
        stock = query_one(
            "SELECT CASE WHEN b.received_date > %s THEN 0 "
            "            ELSE b.qty_received - COALESCE((SELECT SUM(slb.qty_drawn) "
            "                                            FROM SALE_LINE_BATCH slb "
            "                                            JOIN SALE s ON s.sale_id = slb.sale_id "
            "                                            WHERE slb.batch_id = b.batch_id "
            "                                              AND DATE(s.sale_datetime) <= %s), 0) "
            "       END AS qty_as_of "
            "FROM BATCH b "
            "WHERE b.batch_id = %s",
            (stock_date, stock_date, batch_id),
        )
        movements = query(
            "SELECT s.sale_id, s.sale_datetime, slb.qty_drawn "
            "FROM SALE_LINE_BATCH slb "
            "JOIN SALE s ON s.sale_id = slb.sale_id "
            "WHERE slb.batch_id = %s "
            "ORDER BY s.sale_datetime, s.sale_id",
            (batch_id,),
        )
        remaining = batch["qty_received"] if batch else 0
        for mv in movements:           # running stock after each sale
            remaining -= mv["qty_drawn"]
            mv["remaining_after"] = remaining

    medicines = query("SELECT medicine_id, name FROM MEDICINE ORDER BY name")
    batches = query(
        "SELECT b.batch_id, b.lot_number, m.name AS medicine "
        "FROM BATCH b JOIN MEDICINE m ON m.medicine_id = b.medicine_id "
        "WHERE %s IS NULL OR b.medicine_id = %s OR b.batch_id = %s "
        "ORDER BY m.name, b.received_date",
        (medicine_id, medicine_id, batch_id),
    )
    return render_template("timetravel.html", medicines=medicines, batches=batches,
                           medicine_id=medicine_id, as_of=as_of, medicine=medicine, price=price,
                           history=history, batch_id=batch_id, stock_date=stock_date,
                           batch=batch, stock=stock, movements=movements, today=today)
