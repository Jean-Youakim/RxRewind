"""Edge-case test: wrong, missing and extreme input on every form, against the real DB.

Usage:  .venv\\Scripts\\python scripts\\edge_cases_test.py
Run it on a freshly loaded seed (it expects the sample purchase orders 4, 5 and 6),
and rebuild the DB afterwards, because it writes test data:
        .venv\\Scripts\\python scripts\\run_sql.py
"""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app  # noqa: E402
from app.db import query_one  # noqa: E402

app = create_app()
app.config["PROPAGATE_EXCEPTIONS"] = False   # a crash shows up as a 500 page, not a stop
failures = []
TODAY = date.today()
D = lambda days: (TODAY + timedelta(days=days)).isoformat()   # noqa: E731


def value(sql, args=None):
    with app.test_request_context():
        row = query_one(sql, args)
        return list(row.values())[0] if row else None


def post(c, url, data, expect_text, label):
    """POST, follow the redirect, and check the page shows expect_text (and did not crash)."""
    resp = c.post(url, data=data, follow_redirects=True)
    body = resp.get_data(as_text=True)
    texts = [expect_text] if isinstance(expect_text, str) else expect_text
    ok = resp.status_code == 200 and "Traceback" not in body and all(t in body for t in texts)
    print(("ok  " if ok else "FAIL") + f" {label}")
    if not ok:
        missing = [t for t in texts if t not in body]
        print(f"     status {resp.status_code}, missing: {missing}")
        failures.append(label)
    return body


def get(c, url, label, status=200):
    resp = c.get(url)
    ok = resp.status_code == status and "Traceback" not in resp.get_data(as_text=True)
    print(("ok  " if ok else "FAIL") + f" {label} -> {resp.status_code}")
    if not ok:
        failures.append(label)


def same(label, before, after):
    ok = before == after
    print(("ok  " if ok else "FAIL") + f" {label}: {before} -> {after}")
    if not ok:
        failures.append(label)


def receive(c, po_line="", **fields):
    data = {"po_line": po_line, "lot_number": "EDGE-1", "received_date": D(0),
            "expiry_date": D(400), "qty_received": "1", "unit_cost": ""}
    data.update(fields)
    return data


def test_receiving(c):
    batches = lambda: value("SELECT COUNT(*) FROM BATCH")  # noqa: E731
    n = batches()
    post(c, "/batches/receive", receive(c, "4:2", qty_received="41"),
         "only has 40 unit(s) left", "receive more than ordered (41 of 40)")
    post(c, "/batches/receive", receive(c, "4:2", qty_received="30"), "added to stock", "receive 30 of 40")
    post(c, "/batches/receive", receive(c, "4:2", qty_received="11"),
         "only has 10 unit(s) left", "receive 11 when 10 are left")
    post(c, "/batches/receive", receive(c, "4:2", qty_received="10"), "added to stock", "receive the last 10")
    post(c, "/batches/receive", receive(c, "4:2"), "already been fully received", "receive on a finished line")
    same("PO 4 still open while lines 1 and 3 wait", "sent",
         value("SELECT status FROM PURCHASE_ORDER WHERE po_id = 4"))
    page = c.get("/batches/receive").get_data(as_text=True)
    ok = "PO #4 line 2:" not in page
    print(("ok  " if ok else "FAIL") + " finished line hidden from the picker")
    if not ok:
        failures.append("finished line hidden")

    post(c, "/batches/receive", receive(c, "4:1", received_date=D(-10), expiry_date=D(-1)),
         "already expired", "expired box")
    post(c, "/batches/receive", receive(c, "4:1", received_date=D(2)), "cannot be in the future",
         "received date in the future")
    post(c, "/batches/receive", receive(c, "4:1", expiry_date=D(-30), received_date=D(-10)),
         "expiry date must be after", "expiry before received")
    for q in ("0", "-5", "", "abc"):
        post(c, "/batches/receive", receive(c, "4:1", qty_received=q), "at least 1", f"quantity {q!r}")
    post(c, "/batches/receive", receive(c, "4:1", lot_number=""), "lot number", "empty lot number")
    post(c, "/batches/receive", receive(c, "4:1", expiry_date=""), "expiry date", "empty expiry date")
    post(c, "/batches/receive", receive(c, "4:1", unit_cost="-2"), "cannot be negative", "negative cost")
    for bad in ("abc", "4:x", "4", "4:2:1", "999:1"):
        post(c, "/batches/receive", receive(c, bad, medicine_id="", supplier_id=""), "Receive stock",
             f"bad PO line value {bad!r}")
    post(c, "/batches/receive", receive(c, "", medicine_id="1", supplier_id=""), "Medicine and supplier",
         "no PO and no supplier")
    post(c, "/batches/receive", receive(c, "6:1"), "cancelled purchase order", "cancelled PO")

    # no cost typed and no PO: the last price paid is used
    post(c, "/batches/receive", receive(c, "", medicine_id="1", supplier_id="1", lot_number="EDGE-COST"),
         "added to stock", "no cost typed, no PO")
    cost = value("SELECT unit_cost FROM BATCH WHERE lot_number = 'EDGE-COST'")
    print(("ok  " if cost is not None and cost > 0 else "FAIL") + f" cost filled in automatically: {cost}")

    # complete PO 4: it becomes received, and nothing more can be received on it
    post(c, "/batches/receive", receive(c, "4:1", qty_received="30"), "added to stock", "PO 4 line 1 in full")
    post(c, "/batches/receive", receive(c, "4:3", qty_received="30"), "is now fully received",
         "PO 4 line 3 in full")
    same("PO 4 received", "received", value("SELECT status FROM PURCHASE_ORDER WHERE po_id = 4"))

    # a delivery on a draft order means it was sent
    post(c, "/batches/receive", receive(c, "5:1", qty_received="5"), "added to stock", "partial on draft PO 5")
    same("draft PO 5 becomes sent", "sent", value("SELECT status FROM PURCHASE_ORDER WHERE po_id = 5"))
    print(f"     batches added: {batches() - n} (expected 6)")
    if batches() - n != 6:
        failures.append("batch count after receiving")


def test_purchase_orders(c):
    n = value("SELECT COUNT(*) FROM PURCHASE_ORDER")
    base = {"supplier_id": "1", "order_date": D(0), "expected_date": "", "status": "draft"}
    post(c, "/purchase-orders/new", dict(base, medicine_id=["1", "1"], qty_ordered=["5", "5"],
                                         unit_cost=["", ""]), "same medicine is on two lines", "duplicate lines")
    post(c, "/purchase-orders/new", dict(base, medicine_id=["1"], qty_ordered=[""], unit_cost=[""]),
         "quantity of at least 1", "missing quantity")
    post(c, "/purchase-orders/new", dict(base, medicine_id=["1"], qty_ordered=["0"], unit_cost=[""]),
         "quantity of at least 1", "zero quantity")
    post(c, "/purchase-orders/new", dict(base, supplier_id="", medicine_id=["1"], qty_ordered=["5"],
                                         unit_cost=[""]), "Choose the supplier", "no supplier")
    post(c, "/purchase-orders/new", dict(base, status="received", medicine_id=["1"], qty_ordered=["5"],
                                         unit_cost=[""]), "either a draft or sent", "created as received")
    post(c, "/purchase-orders/new", dict(base, expected_date=D(-5), medicine_id=["1"], qty_ordered=["5"],
                                         unit_cost=[""]), "expected date cannot be before", "expected < order")
    same("no PO created by the bad forms", n, value("SELECT COUNT(*) FROM PURCHASE_ORDER"))

    body = post(c, "/purchase-orders/new", dict(base, medicine_id=["3"], qty_ordered=["5"], unit_cost=[""]),
                "created", "PO with automatic cost")
    po = value("SELECT MAX(po_id) FROM PURCHASE_ORDER")
    cost = value("SELECT unit_cost FROM PO_LINE WHERE po_id = %s", (po,))
    print(("ok  " if cost and cost > 0 else "FAIL") + f" automatic PO cost: {cost}")
    st = f"/purchase-orders/{po}/status"
    post(c, st, {"status": "received"}, "becomes received automatically", "set received by hand")
    post(c, st, {"status": "bogus"}, "not allowed", "unknown status")
    post(c, st, {"status": "sent"}, "Status updated", "draft -> sent")
    post(c, "/batches/receive", receive(c, f"{po}:1", qty_received="2"), "added to stock", "partial delivery")
    post(c, st, {"status": "cancelled"}, "cannot be cancelled", "cancel with stock received")
    post(c, "/purchase-orders/4/status", {"status": "sent"}, "can no longer change", "change a received PO")
    post(c, "/purchase-orders/6/status", {"status": "sent"}, "can no longer change", "reopen a cancelled PO")
    get(c, "/purchase-orders/99999", "missing PO", 404)
    get(c, "/purchase-orders/99999/status", "status page needs POST", 405)


def test_sales(c):
    sales = lambda: value("SELECT COUNT(*) FROM SALE")  # noqa: E731
    n = sales()
    post(c, "/sales/cart/add", {"medicine_id": "99999", "qty": "1"}, "does not exist", "unknown medicine id")
    post(c, "/sales/cart/add", {"medicine_id": "1", "qty": "0"}, "at least 1", "quantity 0")
    post(c, "/sales/cart/add", {"medicine_id": "1", "qty": "-3"}, "at least 1", "negative quantity")
    post(c, "/sales/cart/add", {"term": "zzzz-no-such-thing", "qty": "1"}, "No medicine found", "unknown name")
    post(c, "/sales/checkout", {"payment_method": "cash"}, "The cart is empty", "empty cart")

    post(c, "/sales/cart/add", {"medicine_id": "1", "qty": "2"}, "Panadol 500mg", "add Panadol")
    post(c, "/sales/checkout", {"payment_method": "bitcoin"}, "Choose how the customer pays", "bad payment")
    post(c, "/sales/checkout", {}, "Choose how the customer pays", "no payment")
    same("no sale saved by the bad checkouts", n, sales())
    post(c, "/sales/cart/clear", {}, "The cart is empty", "clear cart")

    post(c, "/sales/cart/add", {"medicine_id": "1", "qty": "100000"}, "Panadol", "huge quantity in cart")
    post(c, "/sales/checkout", {"payment_method": "cash"}, "Insufficient", "more than the stock")
    post(c, "/sales/cart/clear", {}, "The cart is empty", "clear cart")

    post(c, "/sales/cart/add", {"medicine_id": "9", "qty": "1"}, "Coumadin", "add Coumadin (Rx)")
    post(c, "/sales/cart/patient", {"patient_id": "1"}, "Coumadin", "choose patient")
    post(c, "/sales/checkout", {"payment_method": "cash", "rx_9": "x:y"}, "requires a prescription",
         "garbage prescription value")
    post(c, "/sales/checkout", {"payment_method": "cash", "rx_9": "2:1"}, "is not for Coumadin",
         "prescription for another medicine")
    post(c, "/sales/cart/clear", {}, "The cart is empty", "clear cart")
    same("no sale saved by the refused checkouts", n, sales())

    # recalled (quarantined) batch 1 is never used, even though it expires first
    q1 = value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 1")
    post(c, "/sales/cart/add", {"medicine_id": "1", "qty": "1"}, "Panadol", "add Panadol")
    post(c, "/sales/checkout", {"payment_method": "cash"}, "completed", "sell Panadol")
    same("quarantined batch untouched", q1, value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 1"))
    get(c, "/sales/99999", "missing sale", 404)


def test_prescriptions(c):
    n = value("SELECT COUNT(*) FROM PRESCRIPTION")
    base = {"patient_id": "1", "doctor_id": "1", "issue_date": D(0), "expiry_date": D(30),
            "medicine_id": ["9", "", ""], "qty_prescribed": ["10", "", ""],
            "refills_allowed": ["0", "", ""], "dosage_instructions": ["", "", ""]}
    cases = [
        ("duplicate medicine", {"medicine_id": ["9", "9", ""], "qty_prescribed": ["10", "10", ""]},
         "same medicine is on two lines"),
        ("no patient", {"patient_id": ""}, "Choose the patient"),
        ("no doctor", {"doctor_id": ""}, "Choose the patient and the doctor"),
        ("quantity 0", {"qty_prescribed": ["0", "", ""]}, "quantity of at least 1"),
        ("refills -1", {"refills_allowed": ["-1", "", ""]}, "Refills must be a whole number"),
        ("refills abc", {"refills_allowed": ["abc", "", ""]}, "Refills must be a whole number"),
        ("issue date in the future", {"issue_date": D(3), "expiry_date": D(30)}, "cannot be in the future"),
        ("already expired", {"issue_date": D(-60), "expiry_date": D(-1)}, "already expired"),
        ("expires before issued", {"issue_date": D(-1), "expiry_date": D(-10)}, "cannot expire before"),
        ("no dates", {"issue_date": "", "expiry_date": ""}, "Enter the issue date"),
    ]
    for label, change, text in cases:
        post(c, "/prescriptions/new", dict(base, **change), text, f"prescription: {label}")
    same("no prescription created by the bad forms", n, value("SELECT COUNT(*) FROM PRESCRIPTION"))
    post(c, "/prescriptions/10/cancel", {}, "was not active", "cancel an already cancelled prescription")


def test_recalls(c):
    post(c, "/recalls/new", {"reason": "x", "severity": "high", "source": ""}, "at least one batch",
         "recall without batches")
    post(c, "/recalls/new", {"reason": "", "severity": "high", "batch_id": "2"}, "reason", "recall without reason")
    post(c, "/recalls/new", {"reason": "x", "severity": "extreme", "batch_id": "2"}, "severity", "bad severity")
    post(c, "/recalls/new", {"reason": "x", "severity": "low", "batch_id": "99999"}, "do not exist",
         "recall a missing batch")
    post(c, "/recalls/1/resolve", {}, "marked as resolved", "resolve recall 1")
    post(c, "/recalls/1/resolve", {}, "was not open", "resolve it again")
    get(c, "/recalls/99999", "missing recall", 404)


def test_medicines_and_people(c):
    post(c, "/medicines/new", {"barcode": "", "name": "", "unit_price": "1"}, "Enter the barcode", "no name")
    post(c, "/medicines/new", {"barcode": "5281001000011", "name": "Copy", "unit_price": "1"},
         "already has this barcode", "duplicate barcode")
    post(c, "/medicines/new", {"barcode": "9990000000099", "name": "Neg", "unit_price": "-1"},
         "cannot be negative", "negative price")
    post(c, "/medicines/new", {"barcode": "9990000000098", "name": "Neg", "unit_price": "1",
                               "reorder_level": "-4"}, "reorder level cannot be negative", "negative reorder")
    post(c, "/patients/1/delete", {}, "cannot be deleted", "delete a patient with sales")
    post(c, "/suppliers/1/delete", {}, "cannot be deleted", "delete a supplier with stock")
    post(c, "/doctors/1/delete", {}, "cannot be deleted", "delete a doctor with prescriptions")
    post(c, "/ingredients/1/delete", {}, "cannot be deleted", "delete an ingredient in use")
    post(c, "/ingredients/interactions/add", {"ingredient_1": "1", "ingredient_2": "1", "severity": "minor"},
         "two different ingredients", "interaction with itself")
    post(c, "/ingredients/interactions/add", {"ingredient_1": "4", "ingredient_2": "1", "severity": "moderate",
                                              "description": "dup"}, "already recorded", "duplicate interaction")
    for url in ("/time-travel?medicine_id=1&as_of=not-a-date", "/time-travel?batch_id=4&stock_date=2026-13-45",
                "/time-travel?medicine_id=99999", "/time-travel?batch_id=99999",
                "/batches?expiring_before=garbage", "/sales?date_from=garbage&date_to=x",
                "/medicines?q=%25%27%22", "/sales/new?q=%27"):
        get(c, url, f"odd input {url}")


def test_staff(c):
    flag = value("SELECT requires_prescription FROM MEDICINE WHERE medicine_id = 9")
    post(c, "/medicines/9/edit", {"barcode": "5281001000097", "name": "Coumadin 5mg", "unit_price": "0.01"},
         "Only the owner can change a medicine", "staff edits a medicine")
    same("staff cannot switch off 'requires prescription'", flag,
         value("SELECT requires_prescription FROM MEDICINE WHERE medicine_id = 9"))
    n = value("SELECT COUNT(*) FROM MEDICINE_INGREDIENT WHERE medicine_id = 9")
    c.post("/medicines/9/ingredients/4/remove")
    same("staff cannot change a composition", n,
         value("SELECT COUNT(*) FROM MEDICINE_INGREDIENT WHERE medicine_id = 9"))
    get(c, "/employees", "staff blocked from employees", 302)


def login(c, user, password):
    c.post("/login", data={"username": user, "password": password})


if __name__ == "__main__":
    with app.test_client() as c:
        login(c, "owner", "owner123")
        for test in (test_receiving, test_purchase_orders, test_sales, test_prescriptions, test_recalls,
                     test_medicines_and_people):
            print(f"--- {test.__name__}")
            test(c)
    with app.test_client() as c:
        login(c, "staff", "staff123")
        print("--- test_staff")
        test_staff(c)
    print("\nFAILURES:", failures or "none")
    sys.exit(1 if failures else 0)
