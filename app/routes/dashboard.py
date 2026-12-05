"""Dashboard: the four things a pharmacist checks every morning."""
from flask import Blueprint, redirect, render_template, url_for

from ..auth import login_required
from ..db import query, query_one

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def home():
    return redirect(url_for("dashboard.index"))


@bp.route("/dashboard")
@login_required
def index():
    low_stock = query(
        "SELECT medicine_id, name, sellable_stock, reorder_level "
        "FROM V_STOCK_BY_MEDICINE "
        "WHERE below_reorder = 1 "
        "ORDER BY sellable_stock"
    )
    expiring = query(
        "SELECT batch_id, lot_number, medicine, expiry_date, days_left, qty_on_hand, is_quarantined "
        "FROM V_EXPIRING_SOON "
        "ORDER BY days_left"
    )
    open_recalls = query(
        "SELECT r.recall_id, r.reason, r.severity, r.recall_date, "
        "       COUNT(DISTINCT t.patient_id) AS patients_to_contact "
        "FROM RECALL r "
        "LEFT JOIN V_RECALL_TRACE t ON t.recall_id = r.recall_id "
        "WHERE r.status = 'open' "
        "GROUP BY r.recall_id, r.reason, r.severity, r.recall_date "
        "ORDER BY r.recall_date DESC"
    )
    today = query_one(
        "SELECT COUNT(DISTINCT s.sale_id) AS sales_count, "
        "       COALESCE(SUM(sl.qty_sold * sl.unit_price), 0) AS total "
        "FROM SALE s "
        "LEFT JOIN SALE_LINE sl ON sl.sale_id = s.sale_id "
        "WHERE DATE(s.sale_datetime) = CURDATE()"
    )
    return render_template("dashboard.html", low_stock=low_stock, expiring=expiring,
                           open_recalls=open_recalls, today=today)
