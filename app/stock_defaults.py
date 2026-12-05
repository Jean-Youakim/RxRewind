"""Values filled in automatically when ordering or receiving stock.

For every medicine this works out, from what is already in the database:
  - the cost: what we last paid that supplier for it (or any supplier,
    or 60% of the selling price for a medicine never bought before),
  - the supplier we last bought it from,
  - a new lot number in the same style as the earlier ones (e.g. PND-2612A),
  - the longest shelf life seen so far, to suggest an expiry date,
  - a suggested order quantity for medicines below their reorder level.
Every value is only a suggestion: the form fields stay editable.
"""
from collections import Counter
from datetime import date
from decimal import Decimal

from .db import query

DEFAULT_SHELF_DAYS = 730  # two years, for a medicine never received before


def _code(name, lots):
    """Lot prefix: the one used most on earlier lots, else 3 letters of the name."""
    prefixes = Counter(l.split("-")[0].upper() for l in lots if "-" in l)
    if prefixes:
        return prefixes.most_common(1)[0][0]
    letters = [c for c in name.upper() if c.isalpha()]
    consonants = [c for c in letters[1:] if c not in "AEIOU"]
    return "".join((letters[:1] + consonants + letters[1:])[:3]) or "LOT"


def _new_lot(code, taken):
    stamp = date.today().strftime("%y%m")
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        lot = f"{code}-{stamp}{letter}"
        if lot.upper() not in taken:
            return lot
    return f"{code}-{stamp}-{len(taken)}"


def medicine_defaults():
    """{medicine_id: {...}} with the suggestions above (keys are ints)."""
    medicines = query(
        "SELECT m.medicine_id, m.name, m.reorder_level, s.sellable_stock, cp.unit_price "
        "FROM MEDICINE m "
        "JOIN V_STOCK_BY_MEDICINE s ON s.medicine_id = m.medicine_id "
        "LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id"
    )
    # every price paid, newest first: received batches and ordered PO lines
    paid = query(
        "SELECT b.medicine_id, b.supplier_id, b.unit_cost, b.received_date AS paid_on, b.batch_id AS n "
        "FROM BATCH b "
        "UNION ALL "
        "SELECT pl.medicine_id, po.supplier_id, pl.unit_cost, po.order_date, 0 "
        "FROM PO_LINE pl JOIN PURCHASE_ORDER po ON po.po_id = pl.po_id "
        "WHERE po.status <> 'cancelled' "
        "ORDER BY paid_on DESC, n DESC"
    )
    batches = query(
        "SELECT medicine_id, lot_number, DATEDIFF(expiry_date, received_date) AS shelf_days "
        "FROM BATCH"
    )

    taken = {b["lot_number"].upper() for b in batches}
    out = {}
    for m in medicines:
        mid = m["medicine_id"]
        mine = [b for b in batches if b["medicine_id"] == mid]
        costs = [p for p in paid if p["medicine_id"] == mid]
        by_supplier = {}
        for p in costs:  # newest first, so the first one per supplier is the latest
            by_supplier.setdefault(p["supplier_id"], p["unit_cost"])
        if costs:
            cost = costs[0]["unit_cost"]
        elif m["unit_price"] is not None:
            cost = (m["unit_price"] * Decimal("0.6")).quantize(Decimal("0.01"))
        else:
            cost = None
        days = [b["shelf_days"] for b in mine if b["shelf_days"]]
        shortfall = (m["reorder_level"] or 0) * 2 - (m["sellable_stock"] or 0)
        lot = _new_lot(_code(m["name"], [b["lot_number"] for b in mine]), taken)
        taken.add(lot.upper())
        out[mid] = {
            "cost": str(cost) if cost is not None else "",
            "cost_by_supplier": {str(k): str(v) for k, v in by_supplier.items()},
            "supplier_id": costs[0]["supplier_id"] if costs else None,
            "lot": lot,
            "shelf_days": max(days) if days else DEFAULT_SHELF_DAYS,
            "suggested_qty": int(shortfall) if shortfall > 0 else None,
        }
    return out


def cost_for(defaults, medicine_id, supplier_id):
    """The cost to use for this medicine bought from this supplier."""
    d = defaults.get(medicine_id)
    if not d:
        return None
    value = d["cost_by_supplier"].get(str(supplier_id)) or d["cost"]
    return Decimal(value) if value else None
