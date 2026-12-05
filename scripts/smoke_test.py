"""Smoke test with Flask's test client: logs in and loads pages against the real DB.

Usage:  .venv\\Scripts\\python scripts\\smoke_test.py
Writes some test data (e.g. a sale), so rebuild the DB afterwards if you want
the pristine seed: .venv\\Scripts\\python scripts\\run_sql.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import create_app  # noqa: E402

app = create_app()
failures = []


def check(client, method, url, expect=200, data=None, contains=None, label=None):
    resp = client.open(url, method=method, data=data)
    body = resp.get_data(as_text=True)
    ok = resp.status_code == expect
    if ok and contains:
        for text in ([contains] if isinstance(contains, str) else contains):
            if text not in body:
                ok = False
                print(f"   missing text: {text!r}")
    if "Traceback" in body or "Internal Server Error" in body or "built-in method" in body:
        ok = False
    status = "ok  " if ok else "FAIL"
    print(f"{status} {method} {url} -> {resp.status_code} {label or ''}")
    if not ok:
        failures.append(url)
        alerts = re.findall(r'alert-(?:danger|warning)[^>]*>\s*(.*?)\s*<button', body, re.S)
        if alerts:
            print("   alerts:", alerts)
    return resp, body


def login(client, username, password):
    return check(client, "POST", "/login", 302, {"username": username, "password": password},
                 label=f"login {username}")


def db_value(sql, args=None):
    with app.app_context():
        from app.db import query_one
        row = query_one(sql, args)
        return list(row.values())[0] if row else None


def phase4_owner(c):
    check(c, "GET", "/medicines", contains="Panadol 500mg")
    check(c, "GET", "/medicines?q=paracetamol", contains=["Adol 500mg", "Doliprane"], label="ingredient search")
    check(c, "GET", "/medicines?q=5281001000097", contains="Coumadin", label="barcode search")
    check(c, "GET", "/medicines/new")
    check(c, "POST", "/medicines/new", 302, {
        "barcode": "9990000000001", "name": "Smoke Test Syrup", "brand": "Test", "dosage_form": "syrup",
        "strength": "100 ml", "category": "Test", "unit_price": "4.00", "reorder_level": "2"})
    mid = db_value("SELECT medicine_id FROM MEDICINE WHERE barcode = %s", ("9990000000001",))
    check(c, "GET", f"/medicines/{mid}/edit", contains="Smoke Test Syrup")
    check(c, "POST", f"/medicines/{mid}/edit", 302, {
        "barcode": "9990000000001", "name": "Smoke Test Syrup", "unit_price": "4.50", "reorder_level": "2"})
    who = db_value("SELECT changed_by FROM MEDICINE_PRICE_HISTORY WHERE medicine_id = %s "
                   "ORDER BY valid_from DESC, history_id DESC LIMIT 1", (mid,))
    price = db_value("SELECT unit_price FROM V_CURRENT_PRICE WHERE medicine_id = %s", (mid,))
    rows = db_value("SELECT COUNT(*) FROM MEDICINE_PRICE_HISTORY WHERE medicine_id = %s", (mid,))
    print(f"   price after owner change: current={price} changed_by={who} history rows={rows}")
    if who != 1 or str(price) != "4.50" or rows not in (1, 2):
        failures.append("record_price")
    check(c, "POST", f"/medicines/{mid}/ingredients/add", 302, {"ingredient_id": "1", "amount_mg": "120"})
    check(c, "POST", f"/medicines/{mid}/ingredients/1/remove", 302)
    check(c, "POST", f"/medicines/{mid}/delete", 302, label="delete unused medicine (history cascades)")
    gone = db_value("SELECT COUNT(*) FROM MEDICINE_PRICE_HISTORY WHERE medicine_id = %s", (mid,))
    if gone != 0 or db_value("SELECT COUNT(*) FROM MEDICINE WHERE medicine_id = %s", (mid,)) != 0:
        failures.append("delete unused medicine")
    check(c, "POST", "/medicines/new", 302, {
        "barcode": "9990000000001", "name": "Smoke Test Syrup", "unit_price": "4.00", "reorder_level": "2"},
        label="re-add test medicine")
    check(c, "POST", "/medicines/new", 200, {"barcode": "9990000000001", "name": "Dup", "unit_price": "1"},
          contains="Another medicine already has this barcode", label="duplicate barcode")
    check(c, "POST", "/medicines/new", 200, {"barcode": "9990000000002", "name": "Neg", "unit_price": "-1"},
          contains="The price cannot be negative", label="CHECK violation")
    resp, body = check(c, "POST", "/medicines/1/delete", 302, label="delete blocked by FK")
    check(c, "GET", "/medicines/1/edit", contains="cannot be deleted", label="friendly FK message")
    check(c, "GET", "/ingredients", contains="Warfarin")
    check(c, "POST", "/ingredients/add", 302, {"name": "Smoke Ingredient"})
    iid = db_value("SELECT ingredient_id FROM INGREDIENT WHERE name = 'Smoke Ingredient'")
    check(c, "POST", "/ingredients/interactions/add", 302,
          {"ingredient_1": str(iid), "ingredient_2": "2", "severity": "minor", "description": "test"})
    n = db_value("SELECT COUNT(*) FROM INGREDIENT_INTERACTION WHERE ingredient_a_id = 2 AND ingredient_b_id = %s", (iid,))
    print(f"   interaction stored sorted (2,{iid}): {n == 1}")
    if n != 1:
        failures.append("interaction sort")
    check(c, "POST", f"/ingredients/interactions/2/{iid}/remove", 302)
    check(c, "POST", f"/ingredients/{iid}/delete", 302)
    check(c, "POST", "/ingredients/1/delete", 302, label="delete used ingredient (blocked)")
    for base, field in (("suppliers", "name"), ("patients", "full_name"), ("doctors", "full_name")):
        check(c, "GET", f"/{base}")
        check(c, "GET", f"/{base}?q=a")
        check(c, "GET", f"/{base}/new")
        check(c, "POST", f"/{base}/new", 302, {field: "Smoke Person", "phone": "+961 1 000 000"})
        check(c, "GET", f"/{base}/1/edit")
        check(c, "POST", f"/{base}/1/delete", 302, label="delete blocked by FK")
    check(c, "GET", "/employees", contains="Karim Nassar")
    check(c, "GET", "/employees/2/edit")


def phase5(c):
    check(c, "GET", "/purchase-orders", contains="Mersaco")
    check(c, "GET", "/purchase-orders?status=sent")
    check(c, "GET", "/purchase-orders?supplier_id=1")
    check(c, "GET", "/purchase-orders/new")
    check(c, "POST", "/purchase-orders/new", 200, {"supplier_id": "1", "order_date": "2026-11-14"},
          contains="Add at least one medicine line", label="PO without lines")
    check(c, "POST", "/purchase-orders/new", 200, {
        "supplier_id": "1", "order_date": "2026-11-14", "expected_date": "2026-11-01", "status": "sent",
        "medicine_id": ["12"], "qty_ordered": ["10"], "unit_cost": ["11.00"]},
        contains="expected date cannot be before", label="PO CHECK dates (rolled back)")
    resp, _ = check(c, "POST", "/purchase-orders/new", 302, {
        "supplier_id": "2", "order_date": "2026-11-14", "expected_date": "2026-11-20", "status": "sent",
        "medicine_id": ["12", "", "16"], "qty_ordered": ["10", "", "20"], "unit_cost": ["11.00", "", "12.50"]})
    po_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
    check(c, "GET", f"/purchase-orders/{po_id}", contains=["Klacid", "Lipitor"])
    check(c, "GET", f"/batches/receive?po_line={po_id}:1", contains=f"PO #{po_id} line 1")
    check(c, "POST", "/batches/receive", 302, {
        "po_line": f"{po_id}:1", "lot_number": "SMK-KLC-1", "expiry_date": "2028-01-01",
        "received_date": "2026-11-14", "qty_received": "10", "unit_cost": ""})
    status = db_value("SELECT status FROM PURCHASE_ORDER WHERE po_id = %s", (po_id,))
    print(f"   PO status after 1 of 2 lines: {status}")
    check(c, "POST", "/batches/receive", 302, {
        "po_line": f"{po_id}:2", "lot_number": "SMK-LPT-1", "expiry_date": "2028-01-01",
        "received_date": "2026-11-14", "qty_received": "20", "unit_cost": "12.50"})
    status2 = db_value("SELECT status FROM PURCHASE_ORDER WHERE po_id = %s", (po_id,))
    supplier = db_value("SELECT supplier_id FROM BATCH WHERE lot_number = 'SMK-LPT-1'")
    print(f"   PO status after 2 of 2 lines: {status2}; batch supplier taken from PO: {supplier}")
    if status != "sent" or status2 != "received" or supplier != 2:
        failures.append("receive_batch PO logic")
    check(c, "GET", "/batches/receive", 200)
    check(c, "POST", "/batches/receive", 302, {
        "po_line": "", "medicine_id": "26", "supplier_id": "4", "lot_number": "SMK-RDX-1",
        "expiry_date": "2027-06-01", "received_date": "2026-11-14", "qty_received": "12", "unit_cost": "4.10"})
    check(c, "POST", "/batches/receive", 200, {
        "po_line": "", "medicine_id": "26", "supplier_id": "4", "lot_number": "SMK-RDX-2",
        "expiry_date": "2026-01-01", "received_date": "2026-11-14", "qty_received": "12", "unit_cost": "4.10"},
        contains="expiry date must be after", label="CHECK expiry > received")
    check(c, "POST", "/batches/receive", 200, {
        "po_line": "6:1", "lot_number": "SMK-X", "expiry_date": "2028-01-01",
        "received_date": "2026-11-14", "qty_received": "5", "unit_cost": "1"},
        contains="cancelled purchase order", label="rule: cancelled PO")
    # a received order is final: cancelling it is refused
    check(c, "POST", f"/purchase-orders/{po_id}/status", 302, {"status": "cancelled"})
    check(c, "GET", f"/purchase-orders/{po_id}", contains="status is final")
    if db_value("SELECT status FROM PURCHASE_ORDER WHERE po_id = %s", (po_id,)) != "received":
        failures.append("received PO was cancelled")
    check(c, "GET", "/batches", contains="PND-2405A")
    check(c, "GET", "/batches?medicine_id=1&quarantined=yes&in_stock=1", contains="PND-2405A")
    check(c, "GET", "/batches?expiring_before=2026-12-01&quarantined=no")


def phase6(c):
    check(c, "GET", "/sales/new", contains="The cart is empty")
    check(c, "POST", "/sales/cart/add", 302, {"term": "5281001000011", "qty": "2"}, label="add by barcode")
    check(c, "POST", "/sales/cart/add", 302, {"term": "Advil", "qty": "1"}, label="add by unique name")
    resp, _ = check(c, "POST", "/sales/cart/add", 302, {"term": "Panadol", "qty": "1"}, label="ambiguous name")
    print("   ambiguous redirect ->", resp.headers["Location"])
    check(c, "GET", "/sales/new?q=Panadol&qty=1", contains=["Panadol Extra", "Panadol Cold"])
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "7", "qty": "1"})
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "2", "qty": "1"})
    check(c, "GET", "/sales/new", contains=["MODERATE interaction", "Same ingredient twice", "Paracetamol"],
          label="warnings shown before checkout")
    check(c, "POST", "/sales/cart/update", 302, {"medicine_id": "2", "qty": "0"}, label="remove line")
    adv16_before = db_value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 16")
    resp, _ = check(c, "POST", "/sales/checkout", 302, {"payment_method": "card"}, label="OTC checkout")
    sale_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
    check(c, "GET", f"/sales/{sale_id}", contains=["ADV-23090", "PND-2506B", "Aspirin Protect"],
          label="receipt shows lots (FEFO)")
    adv16_after = db_value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 16")
    print(f"   Advil FEFO batch 16: {adv16_before} -> {adv16_after}")
    if adv16_after != adv16_before - 1:
        failures.append("FEFO stock decrement")

    # prescription medicine: patient required, prescription chosen
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "9", "qty": "5"})
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "7", "qty": "1"})
    check(c, "GET", "/sales/new", contains="required: the cart has a prescription medicine")
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "1"})
    check(c, "GET", "/sales/new", contains=["Prescription for Coumadin", "#1 line 1 by Dr. Samir Aoun",
                                             "MAJOR interaction"], label="Rx picker + major warning")
    used_before = db_value("SELECT fills_used FROM V_RX_LINE_FILLS WHERE prescription_id = 1 AND line_no = 1")
    resp, _ = check(c, "POST", "/sales/checkout", 302, {"payment_method": "insurance", "rx_9": "1:1"},
                    label="Rx checkout")
    check(c, "GET", resp.headers["Location"], contains="Prescription #1 line 1")
    used = db_value("SELECT fills_used FROM V_RX_LINE_FILLS WHERE prescription_id = 1 AND line_no = 1")
    print(f"   prescription 1 line 1 fills used: {used_before} -> {used}")
    if used != used_before + 1:
        failures.append("Rx fill count")


    # failing sale: Panadol OK, Klacid line is rejected (prescription 10 expired) -> whole sale rolled back
    sales_before = db_value("SELECT COUNT(*) FROM SALE")
    pnd_before = db_value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 12")
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "1", "qty": "1"})
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "12", "qty": "1"})
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "9"})
    check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash", "rx_12": "9:1"})
    check(c, "GET", "/sales/new", contains=["Sale not completed", "Prescription #9 line 1 has expired"],
          label="rule message shown as alert")
    sales_after = db_value("SELECT COUNT(*) FROM SALE")
    pnd_after = db_value("SELECT qty_on_hand FROM BATCH WHERE batch_id = 12")
    print(f"   rollback: sales {sales_before}->{sales_after}, Panadol batch 12 {pnd_before}->{pnd_after}")
    if sales_before != sales_after or pnd_before != pnd_after:
        failures.append("checkout rollback")
    check(c, "POST", "/sales/cart/clear", 302)

    # prescription of another patient
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "9", "qty": "2"})
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "2"})
    check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash", "rx_9": "1:1"})
    check(c, "GET", "/sales/new", contains="belongs to a different patient")
    check(c, "POST", "/sales/cart/clear", 302)
    # prescription-only medicine without any prescription
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "9", "qty": "1"})
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "2"})
    check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash"})
    check(c, "GET", "/sales/new", contains="requires a prescription")
    check(c, "POST", "/sales/cart/clear", 302)

    check(c, "GET", "/sales", contains="Walk-in")
    check(c, "GET", "/sales?patient_id=1", contains="Georges Khoury")
    check(c, "GET", "/sales?date_from=2026-11-01&date_to=2026-11-14")
    check(c, "GET", "/prescriptions", contains="Coumadin")
    check(c, "GET", "/prescriptions?patient_id=1&status=usable", contains="Lipitor")
    check(c, "GET", "/prescriptions?prescription_id=2", contains="Augmentin")
    check(c, "GET", "/prescriptions?prescription_id=1", contains=["Coumadin", "Lipitor"], label="2-line prescription")
    check(c, "GET", "/prescriptions/new?patient_id=5&medicine_id=24")
    check(c, "POST", "/prescriptions/new", 302, {
        "patient_id": "3", "doctor_id": "2", "issue_date": "2026-11-14", "expiry_date": "2026-12-14",
        "medicine_id": ["11", "18", ""], "qty_prescribed": ["21", "10", ""],
        "refills_allowed": ["0", "1", "0"],
        "dosage_instructions": ["1 capsule every 8 hours", "1 tablet daily", ""]})
    rx = db_value("SELECT MAX(prescription_id) FROM PRESCRIPTION")
    lines = db_value("SELECT COUNT(*) FROM PRESCRIPTION_LINE WHERE prescription_id = %s", (rx,))
    print(f"   new prescription #{rx} has {lines} lines")
    if lines != 2:
        failures.append("prescription lines")
    # one fill gives at most qty_prescribed units (21 Amoxil on the new line)
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "11", "qty": "22"})
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "3"})
    check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash", "rx_11": f"{rx}:1"})
    check(c, "GET", "/sales/new", contains="allows at most 21 units per fill", label="rule: qty per fill")
    check(c, "POST", "/sales/cart/update", 302, {"medicine_id": "11", "qty": "21"})
    resp, _ = check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash", "rx_11": f"{rx}:1"},
                    label="fill the new prescription line")
    check(c, "POST", "/sales/cart/add", 302, {"medicine_id": "11", "qty": "1"})
    check(c, "POST", "/sales/cart/patient", 302, {"patient_id": "3"})
    check(c, "POST", "/sales/checkout", 302, {"payment_method": "cash", "rx_11": f"{rx}:1"})
    check(c, "GET", "/sales/new", contains="has no fills left", label="rule: fills used up")
    check(c, "POST", "/sales/cart/clear", 302)
    check(c, "POST", "/prescriptions/new", 200, {
        "patient_id": "3", "doctor_id": "2", "issue_date": "2026-11-14", "expiry_date": "2026-11-01",
        "medicine_id": ["11", "", ""], "qty_prescribed": ["21", "", ""], "refills_allowed": ["0", "0", "0"],
        "dosage_instructions": ["", "", ""]},
        contains="cannot expire before it was issued", label="CHECK prescription dates (rolled back)")
    if db_value("SELECT MAX(prescription_id) FROM PRESCRIPTION") != rx:
        failures.append("prescription rollback")
    check(c, "POST", f"/prescriptions/{rx}/cancel", 302)


def phase7(c):
    from datetime import date, timedelta
    check(c, "GET", "/recalls", contains="dissolution")
    check(c, "GET", "/recalls/1", contains=["Patients to contact (3)", "Rita Gemayel", "+961 76 803 114",
                                            "walk-in customers"])
    check(c, "GET", "/recalls/new")
    check(c, "GET", "/recalls/new?medicine_id=16", contains="LPT-6650")
    check(c, "GET", "/recalls/new?lot=LPT-6650", contains="LPT-6650")
    check(c, "POST", "/recalls/new", 200, {"reason": "Nothing", "severity": "low", "source": ""},
          contains="Select at least one batch", label="rule: no batches")
    resp, _ = check(c, "POST", "/recalls/new", 302, {
        "reason": "Mislabelled blister packs", "severity": "high", "source": "Pfizer",
        "batch_id": ["26"]})
    recall_id = int(resp.headers["Location"].rstrip("/").split("/")[-1])
    check(c, "GET", f"/recalls/{recall_id}", contains=["Georges Khoury", "LPT-6650", "quarantined"])
    q = db_value("SELECT is_quarantined FROM BATCH WHERE batch_id = 26")
    print(f"   batch 26 quarantined by the recall: {q}")
    if q != 1:
        failures.append("recall quarantine")
    check(c, "POST", f"/recalls/{recall_id}/resolve", 302)
    check(c, "GET", f"/recalls/{recall_id}", contains="resolved")

    d150 = (date.today() - timedelta(days=150)).isoformat()
    d60 = (date.today() - timedelta(days=60)).isoformat()
    check(c, "GET", "/time-travel", contains="Time travel")
    check(c, "GET", f"/time-travel?medicine_id=1&as_of={d150}", contains=["$3.00", "Full price history"],
          label="price 150 days ago")
    check(c, "GET", f"/time-travel?medicine_id=1&as_of={date.today().isoformat()}", contains="$3.50")
    check(c, "GET", "/time-travel?medicine_id=1&as_of=2020-01-01", contains="had no price yet")
    check(c, "GET", f"/time-travel?batch_id=4&stock_date={d60}", contains="46 unit(s)", label="stock 60 days ago")
    check(c, "GET", "/time-travel?batch_id=4&stock_date=2020-01-01", contains="0 unit(s)")


def phase4_staff(c):
    check(c, "GET", "/employees", 302, label="staff blocked from employees")
    for url in ("/dashboard", "/medicines", "/ingredients", "/suppliers", "/patients", "/doctors",
                "/purchase-orders", "/batches", "/batches/receive", "/sales/new", "/sales",
                "/prescriptions", "/recalls", "/recalls/1", "/time-travel?medicine_id=10", "/sales/1"):
        check(c, "GET", url, label="staff")
    check(c, "GET", "/medicines/new", 302, label="staff blocked from adding medicines")
    before = db_value("SELECT unit_price FROM V_CURRENT_PRICE WHERE medicine_id = 3")
    check(c, "POST", "/medicines/3/edit", 302, {
        "barcode": "5281001000035", "name": "Adol 500mg", "brand": "Julphar", "dosage_form": "tablet",
        "strength": "500 mg", "category": "Pain & fever", "unit_price": "0.01", "reorder_level": "20"})
    after = db_value("SELECT unit_price FROM V_CURRENT_PRICE WHERE medicine_id = 3")
    print(f"   staff price change ignored: {before} -> {after}")
    if before != after:
        failures.append("staff changed a price")


def db_permissions():
    """With the role accounts of sql/03_users.sql, the DATABASE refuses staff writes
    to prices, employees and stock, and reads of password hashes (errors 1142/1143),
    whatever the application does."""
    import os
    import pymysql
    if not os.environ.get("DB_STAFF_USER"):
        print("   (DB_STAFF_USER not set: role accounts not tested)")
        return
    conn = pymysql.connect(host=os.environ.get("DB_HOST", "127.0.0.1"), user=os.environ["DB_STAFF_USER"],
                           password=os.environ.get("DB_STAFF_PASSWORD", ""),
                           database=os.environ.get("DB_NAME", "rxrewind"))
    for sql in ("INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by) "
                "VALUES (1, 0.01, NOW(), 2)",
                "UPDATE EMPLOYEE SET role = 'owner' WHERE employee_id = 2",
                "DELETE FROM MEDICINE WHERE medicine_id = 26",
                # stock may only change through V_SELLABLE_BATCH, never on BATCH directly
                "UPDATE BATCH SET qty_on_hand = 0 WHERE batch_id = 2",
                # staff cannot read the password hashes
                "SELECT password_hash FROM EMPLOYEE"):
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                cur.fetchall()
            print("FAIL staff account was allowed:", sql[:60])
            failures.append("db permission")
            conn.rollback()
        except pymysql.MySQLError as e:
            print(f"ok   staff account refused ({e.args[0]}): {sql[:60]}")
    conn.close()


def main():
    with app.test_client() as c:
        check(c, "GET", "/dashboard", 302, label="redirects to login when logged out")
        check(c, "POST", "/login", 200, {"username": "owner", "password": "wrong"},
              contains="Wrong username or password")
        login(c, "owner", "owner123")
        check(c, "GET", "/dashboard", contains=["Today's sales", "Low stock", "Open recalls"])
        phase4_owner(c)
        phase5(c)
        phase6(c)
        phase7(c)
        check(c, "GET", "/logout", 302)
        login(c, "staff", "staff123")
        phase4_staff(c)
        check(c, "GET", "/logout", 302)
    db_permissions()

    print()
    print("FAILURES:", failures if failures else "none")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
