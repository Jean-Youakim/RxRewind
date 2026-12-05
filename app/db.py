"""Database helpers: one PyMySQL connection per request, raw parameterized SQL only.

Every executed statement is recorded in g.sql_log so pages can show a
"Show SQL" panel with the exact SQL that ran.
"""
import os
import re
from contextlib import contextmanager

import pymysql
import pymysql.cursors
from flask import g, session


def _credentials():
    """Database account to use: owner when the owner is logged in, staff
    when a staff member is logged in (see sql/03_users.sql). Before login (the
    login page, which must read EMPLOYEE.password_hash) and whenever the two
    role accounts are not configured in .env, the main account DB_USER is used.
    That way staff never needs to read the password hashes."""
    role = {"owner": "OWNER", "staff": "STAFF"}.get(session.get("role"))
    user = os.environ.get(f"DB_{role}_USER") if role else None
    if user:
        return user, os.environ.get(f"DB_{role}_PASSWORD", "")
    return os.environ["DB_USER"], os.environ["DB_PASSWORD"]


def get_db():
    if "db" not in g:
        user, password = _credentials()
        g.db = pymysql.connect(
            host=os.environ.get("DB_HOST", "127.0.0.1"),
            user=user,
            password=password,
            database=os.environ.get("DB_NAME", "rxrewind"),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def log_sql(text):
    g.setdefault("sql_log", []).append(text)


def run(cur, sql, args=None):
    """Execute one statement on a cursor and record it for the SQL panel."""
    log_sql(cur.mogrify(sql, args))
    cur.execute(sql, args)
    return cur


def query(sql, args=None):
    with get_db().cursor() as cur:
        run(cur, sql, args)
        return cur.fetchall()


def query_one(sql, args=None):
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql, args=None):
    """Run a single INSERT/UPDATE/DELETE (autocommit). Returns the new id or row count."""
    with get_db().cursor() as cur:
        run(cur, sql, args)
        return cur.lastrowid or cur.rowcount


class RuleError(Exception):
    """A business rule was broken (e.g. not enough stock). The message is shown
    to the user as-is and the surrounding transaction is rolled back."""


@contextmanager
def transaction():
    """Multi-step write: START TRANSACTION ... COMMIT, or ROLLBACK on any error."""
    conn = get_db()
    log_sql("START TRANSACTION")
    conn.begin()
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
        log_sql("COMMIT")
    except Exception:
        conn.rollback()
        log_sql("ROLLBACK")
        raise


# Plain-language messages for constraint names, shown to pharmacy staff.
CHECK_MESSAGES = {
    "chk_employee_role": "Role must be owner or staff.",
    "chk_medicine_reorder_level": "The reorder level cannot be negative.",
    "chk_price_history_unit_price": "The price cannot be negative.",
    "chk_medicine_ingredient_amount": "The ingredient amount must be greater than 0.",
    "chk_interaction_severity": "Severity must be minor, moderate or major.",
    "chk_interaction_order": "An ingredient cannot interact with itself.",
    "chk_po_status": "That purchase order status is not allowed.",
    "chk_po_dates": "The expected date cannot be before the order date.",
    "chk_po_line_qty": "The ordered quantity must be at least 1.",
    "chk_po_line_cost": "The unit cost cannot be negative.",
    "chk_batch_qty_received": "The received quantity must be at least 1.",
    "chk_batch_qty_on_hand": "Stock on hand must be between 0 and the quantity received.",
    "chk_batch_unit_cost": "The unit cost cannot be negative.",
    "chk_batch_dates": "The expiry date must be after the received date.",
    "chk_batch_po_link": "A purchase order and its line must be given together.",
    "chk_recall_severity": "Severity must be low, medium or high.",
    "chk_recall_status": "Recall status must be open or resolved.",
    "chk_prescription_status": "Prescription status must be active or cancelled.",
    "chk_prescription_dates": "The prescription cannot expire before it was issued.",
    "chk_rx_line_qty": "The prescribed quantity must be at least 1.",
    "chk_rx_line_refills": "Refills cannot be negative.",
    "chk_sale_payment": "Payment must be cash, card or insurance.",
    "chk_sale_line_qty": "The quantity must be at least 1.",
    "chk_sale_line_price": "The price cannot be negative.",
    "chk_sale_line_rx_link": "A prescription and its line must be given together.",
    "chk_slb_qty": "The quantity drawn must be at least 1.",
}

TABLE_WORDS = {
    "MEDICINE_PRICE_HISTORY": "its price history",
    "MEDICINE_INGREDIENT": "medicine compositions",
    "INGREDIENT_INTERACTION": "ingredient interactions",
    "PURCHASE_ORDER": "purchase orders",
    "PO_LINE": "purchase order lines",
    "BATCH": "stock batches",
    "RECALL": "recalls",
    "RECALL_BATCH": "recalls",
    "PRESCRIPTION": "prescriptions",
    "PRESCRIPTION_LINE": "prescriptions",
    "SALE": "sales",
    "SALE_LINE": "sales",
    "SALE_LINE_BATCH": "sales",
}

UNIQUE_MESSAGES = {
    "uq_employee_username": "That username is already taken.",
    "uq_medicine_barcode": "Another medicine already has this barcode.",
    "uq_ingredient_name": "An ingredient with this name already exists.",
    "uq_price_history_medicine_from": "This price change was already recorded.",
    "PRIMARY": "This entry already exists.",
}


def friendly_error(exc):
    """Turn a MySQL error (or a RuleError) into a sentence a non-expert can act on."""
    if isinstance(exc, RuleError):
        return str(exc)
    code = exc.args[0] if exc.args else None
    msg = str(exc.args[1]) if len(exc.args) > 1 else str(exc)
    if code == 1142:  # the database account has no privilege for this statement
        return "Your account is not allowed to do this (database permission)."
    if code == 1369:  # WITH CHECK OPTION of a view
        return "That change is not allowed through this view (it would leave the view's rows)."
    if code == 1451:
        match = re.search(r"`rxrewind`\.`(\w+)`", msg, re.IGNORECASE)
        used_by = TABLE_WORDS.get(match.group(1).upper(), match.group(1)) if match else "other records"
        return (f"This record cannot be deleted because it is still used by {used_by}. "
                "Pharmacy records are kept for traceability.")
    if code == 1452:
        return "A linked record does not exist or does not match (check the selected items)."
    if code == 1062:
        for key, text in UNIQUE_MESSAGES.items():
            if key in msg:
                return text
        return "This value already exists."
    if code == 3819:
        for key, text in CHECK_MESSAGES.items():
            if key in msg:
                return text
        return "One of the values is not allowed."
    if code == 1048:
        return "A required field is empty."
    if code == 1406:
        return "One of the values is too long."
    if code in (1292, 1366, 1265):
        return "One of the values has the wrong format (check dates and numbers)."
    return f"Database error: {msg}"
