"""Business rules of RxRewind, written as plain SQL (SELECT / INSERT / UPDATE).

Each function is given the cursor of ONE open transaction (db.transaction()):
if any step fails, by a RuleError raised here or by a constraint of the
database (CHECK, FOREIGN KEY, ...), the caller rolls the whole transaction
back, so a sale, a delivery or a recall is saved completely or not at all.

    record_price()   every price change becomes a row of MEDICINE_PRICE_HISTORY
    add_sale_line()  prescription rules, price snapshot, first-expiry-first-out
                     draws from the batches, stock decrement
    receive_batch()  new stock, linked to its purchase order line if any
    create_recall()  recall + its batches, which are quarantined
"""
from datetime import date

from .db import RuleError, run


def one(cur, sql, args=None):
    """Run a SELECT and return its first row (or None)."""
    return run(cur, sql, args).fetchone()


# ---------------------------------------------------------------------------
# Prices
# ---------------------------------------------------------------------------
def record_price(cur, medicine_id, unit_price, employee_id):
    """Store a new price for a medicine (only if it differs from the current one).

    MEDICINE has no price column: the current price is the latest row of
    MEDICINE_PRICE_HISTORY (view V_CURRENT_PRICE). valid_from has 1-second
    precision and is UNIQUE per medicine, so a second change within the same
    second updates that row instead of inserting a duplicate.
    Returns True when a price was written.
    """
    current = one(cur, "SELECT unit_price FROM V_CURRENT_PRICE WHERE medicine_id = %s",
                  (medicine_id,))
    if current and current["unit_price"] == unit_price:
        return False
    same_second = one(cur,
                      "SELECT history_id FROM MEDICINE_PRICE_HISTORY "
                      "WHERE medicine_id = %s AND valid_from = NOW()", (medicine_id,))
    if same_second:
        run(cur, "UPDATE MEDICINE_PRICE_HISTORY SET unit_price = %s, changed_by = %s "
                 "WHERE history_id = %s",
            (unit_price, employee_id, same_second["history_id"]))
    else:
        run(cur, "INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by) "
                 "VALUES (%s, %s, NOW(), %s)",
            (medicine_id, unit_price, employee_id))
    return True


# ---------------------------------------------------------------------------
# Point of sale
# ---------------------------------------------------------------------------
def add_sale_line(cur, sale_id, patient_id, medicine_id, qty, rx_ref=None):
    """Add one medicine to an open sale and draw it from stock.

    rx_ref = (prescription_id, line_no) for a prescription-only medicine.
    Steps:
      1. the medicine exists and has a current price
      2. enough sellable stock (not expired, not quarantined)
      3. prescription-only: a valid prescription line for THIS patient, with
         fills left and at most qty_prescribed units in one fill
      4. INSERT the SALE_LINE with a snapshot of today's price
      5. draw the units from the batches that expire first (FEFO): one
         SALE_LINE_BATCH row per batch used, and qty_on_hand decreases
    """
    if not qty or qty < 1:
        raise RuleError("Quantity must be at least 1.")

    # 1. medicine and its current price
    med = one(cur,
              "SELECT m.name, m.requires_prescription, p.unit_price "
              "FROM MEDICINE m LEFT JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id "
              "WHERE m.medicine_id = %s", (medicine_id,))
    if not med:
        raise RuleError("Medicine not found.")
    if med["unit_price"] is None:
        raise RuleError(f"{med['name']} has no price yet.")

    # 2. sellable stock
    stock = one(cur,
                "SELECT COALESCE(SUM(qty_on_hand), 0) AS available "
                "FROM V_SELLABLE_BATCH WHERE medicine_id = %s", (medicine_id,))
    if stock["available"] < qty:
        raise RuleError(f"Insufficient non-expired, non-quarantined stock for {med['name']} "
                        f"(available: {stock['available']}).")

    # 3. prescription rules
    prescription_id = rx_line_no = None
    if med["requires_prescription"]:
        if not rx_ref:
            raise RuleError(f"{med['name']} requires a prescription.")
        prescription_id, rx_line_no = rx_ref
        # Lock this prescription until COMMIT/ROLLBACK (locking read): a second checkout
        # using the SAME prescription waits here, so two sales cannot both use its last fill.
        # (The row of PRESCRIPTION is locked: staff may UPDATE it, which FOR UPDATE requires.)
        run(cur, "SELECT prescription_id FROM PRESCRIPTION WHERE prescription_id = %s FOR UPDATE",
            (prescription_id,))
        rx = one(cur,
                 "SELECT medicine_id, patient_id, status, qty_prescribed, fills_allowed, "
                 "       expiry_date < CURDATE() AS is_expired "
                 "FROM V_RX_LINE_FILLS WHERE prescription_id = %s AND line_no = %s",
                 (prescription_id, rx_line_no))
        label = f"Prescription #{prescription_id} line {rx_line_no}"
        if not rx:
            raise RuleError(f"{label} not found.")
        if rx["medicine_id"] != medicine_id:
            raise RuleError(f"{label} is not for {med['name']}.")
        if rx["status"] != "active":
            raise RuleError(f"{label} is cancelled.")
        if rx["is_expired"]:
            raise RuleError(f"{label} has expired.")
        if patient_id is None or rx["patient_id"] != patient_id:
            raise RuleError(f"{label} belongs to a different patient.")
        if qty > rx["qty_prescribed"]:
            raise RuleError(f"{label} allows at most {rx['qty_prescribed']} units per fill.")
        # Count the fills with a locking read (FOR SHARE): unlike a plain SELECT, it
        # sees the fills COMMITTED by the checkout we just waited for.
        used = one(cur, "SELECT COUNT(*) AS n FROM SALE_LINE "
                        "WHERE prescription_id = %s AND rx_line_no = %s FOR SHARE",
                   (prescription_id, rx_line_no))["n"]
        if rx["fills_allowed"] - used <= 0:
            raise RuleError(f"{label} has no fills left.")

    # 4. the sale line, with the price in force now
    line_no = one(cur, "SELECT COALESCE(MAX(line_no), 0) + 1 AS next_line "
                       "FROM SALE_LINE WHERE sale_id = %s", (sale_id,))["next_line"]
    run(cur,
        "INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, "
        "                       prescription_id, rx_line_no) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (sale_id, line_no, medicine_id, qty, med["unit_price"], prescription_id, rx_line_no))

    # 5. FEFO: earliest expiry first
    batches = run(cur,
                  "SELECT batch_id, qty_on_hand FROM V_SELLABLE_BATCH "
                  "WHERE medicine_id = %s AND qty_on_hand > 0 "
                  "ORDER BY expiry_date, batch_id", (medicine_id,)).fetchall()
    remaining = qty
    for b in batches:
        if remaining == 0:
            break
        take = min(remaining, b["qty_on_hand"])
        run(cur,
            "INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) "
            "VALUES (%s, %s, %s, %s, %s)",
            (sale_id, line_no, b["batch_id"], medicine_id, take))
        # updated THROUGH the view: WITH CHECK OPTION guarantees it is still sellable
        run(cur,
            "UPDATE V_SELLABLE_BATCH SET qty_on_hand = qty_on_hand - %s "
            "WHERE batch_id = %s AND qty_on_hand >= %s",
            (take, b["batch_id"], take))
        if cur.rowcount != 1:     # another sale took these units in the meantime
            raise RuleError("Stock changed while selling; please try again.")
        remaining -= take
    if remaining:
        raise RuleError(f"Insufficient stock for {med['name']}.")
    return line_no


# ---------------------------------------------------------------------------
# Receiving stock
# ---------------------------------------------------------------------------
def receive_batch(cur, medicine_id, supplier_id, lot_number, received_date, expiry_date,
                  qty_received, unit_cost, po_id=None, po_line_no=None):
    """Insert a new batch (fully on hand). Returns the new batch_id.

    With a purchase order line, the supplier and the medicine are taken from
    the order (the composite foreign keys of BATCH also enforce this), a line
    can never receive more than was ordered, and the order becomes 'received'
    once every one of its lines has been delivered in full.
    """
    if not qty_received or qty_received < 1:
        raise RuleError("The received quantity must be at least 1.")
    if not lot_number:
        raise RuleError("Enter the lot number written on the box.")
    try:
        received = date.fromisoformat(str(received_date))
        expiry = date.fromisoformat(str(expiry_date))
    except ValueError:
        raise RuleError("Enter both the received date and the expiry date.")
    if received > date.today():
        raise RuleError("The received date cannot be in the future.")
    if expiry <= received:
        raise RuleError("The expiry date must be after the received date.")
    if expiry <= date.today():
        raise RuleError("This box has already expired: it cannot be added to the stock.")
    if unit_cost is not None and unit_cost < 0:
        raise RuleError("The unit cost cannot be negative.")

    if po_id:
        # Lock the order until COMMIT/ROLLBACK (locking read): a second delivery on the
        # SAME order waits here, so two deliveries cannot both fill what is left to receive.
        po = one(cur, "SELECT supplier_id, status FROM PURCHASE_ORDER WHERE po_id = %s FOR UPDATE",
                 (po_id,))
        if not po:
            raise RuleError("Purchase order not found.")
        if po["status"] == "cancelled":
            raise RuleError("Cannot receive stock on a cancelled purchase order.")
        if po["status"] == "received":
            raise RuleError(f"Purchase order #{po_id} has already been fully received.")
        # FOR SHARE (also a locking read) sees the deliveries COMMITTED by the one we
        # waited for; a plain SELECT could read an older snapshot.
        line = one(cur,
                   "SELECT pl.medicine_id, pl.qty_ordered, "
                   "       (SELECT COALESCE(SUM(b.qty_received), 0) FROM BATCH b "
                   "        WHERE b.po_id = pl.po_id AND b.po_line_no = pl.line_no "
                   "        FOR SHARE) AS qty_done "
                   "FROM PO_LINE pl WHERE pl.po_id = %s AND pl.line_no = %s",
                   (po_id, po_line_no))
        if not line:
            raise RuleError("Purchase order line not found.")
        if medicine_id and medicine_id != line["medicine_id"]:
            raise RuleError("This medicine is not the one ordered on that PO line.")
        left = line["qty_ordered"] - line["qty_done"]
        if left <= 0:
            raise RuleError(f"PO #{po_id} line {po_line_no} has already been fully received.")
        if qty_received > left:
            raise RuleError(f"PO #{po_id} line {po_line_no} only has {left} unit(s) left to receive "
                            f"({line['qty_done']} of {line['qty_ordered']} already received).")
        medicine_id, supplier_id = line["medicine_id"], po["supplier_id"]
    elif not medicine_id or not supplier_id:
        raise RuleError("Medicine and supplier are required.")
    if unit_cost is None:
        raise RuleError("Enter the unit cost.")

    run(cur,
        "INSERT INTO BATCH (lot_number, received_date, expiry_date, qty_received, qty_on_hand, "
        "                   unit_cost, medicine_id, supplier_id, po_id, po_line_no) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (lot_number, received_date, expiry_date, qty_received, qty_received,
         unit_cost, medicine_id, supplier_id, po_id, po_line_no))
    batch_id = cur.lastrowid

    if po_id:
        # lines of this order that are not delivered in full yet (correlated subquery)
        missing = one(cur,
                      "SELECT COUNT(*) AS n FROM PO_LINE pl "
                      "WHERE pl.po_id = %s "
                      "  AND pl.qty_ordered > (SELECT COALESCE(SUM(b.qty_received), 0) FROM BATCH b "
                      "                        WHERE b.po_id = pl.po_id AND b.po_line_no = pl.line_no "
                      "                        FOR SHARE)",
                      (po_id,))["n"]
        if missing == 0:
            run(cur, "UPDATE PURCHASE_ORDER SET status = 'received' WHERE po_id = %s", (po_id,))
        elif po["status"] == "draft":
            # goods arrived, so the order was evidently sent
            run(cur, "UPDATE PURCHASE_ORDER SET status = 'sent' WHERE po_id = %s", (po_id,))
    return batch_id


# ---------------------------------------------------------------------------
# Recalls
# ---------------------------------------------------------------------------
def create_recall(cur, reason, severity, source, employee_id, batch_ids):
    """Create a recall for the given batches and quarantine them. Returns recall_id."""
    batch_ids = sorted(set(batch_ids))
    if not batch_ids:
        raise RuleError("Select at least one batch to recall.")
    found = one(cur, "SELECT COUNT(*) AS n FROM BATCH WHERE batch_id IN %s", (batch_ids,))["n"]
    if found != len(batch_ids):
        raise RuleError("One or more batch ids do not exist.")

    run(cur,
        "INSERT INTO RECALL (reason, severity, recall_date, status, source, employee_id) "
        "VALUES (%s, %s, CURDATE(), 'open', %s, %s)",
        (reason, severity, source, employee_id))
    recall_id = cur.lastrowid
    for batch_id in batch_ids:
        run(cur, "INSERT INTO RECALL_BATCH (recall_id, batch_id) VALUES (%s, %s)",
            (recall_id, batch_id))
    # a recalled batch must never be sold again
    run(cur,
        "UPDATE BATCH SET is_quarantined = TRUE "
        "WHERE batch_id IN (SELECT batch_id FROM RECALL_BATCH WHERE recall_id = %s)",
        (recall_id,))
    return recall_id
