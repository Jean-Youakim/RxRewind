-- =====================================================================
-- RxRewind - 05_queries.sql                       (COE 418, Ch. 4, 5, 6)
-- Labeled queries for the report and the presentation, in the order of
-- Chapter 5 (simple queries, sorting, aggregation, nested queries,
-- multi-table queries, set operations, data modification, transactions).
-- "RA:" gives the equivalent relational algebra expression (Chapter 4).
-- "GUI:" names the page of the application that runs the same query.
--
-- Run AFTER 01..04. Some statements are SUPPOSED to fail (they show the
-- constraints at work), so run with --force:
--   mysql -u rxrewind -p --force --table < sql/05_queries.sql
-- Every data-changing example is inside a transaction that is rolled back,
-- so the data is unchanged afterwards.
--
-- MySQL helpers used below that are not in the Chapter 5 slides (one line each):
--   CURDATE() / NOW()         current date / date-time (CURRENT_DATE in the slides)
--   CURDATE() - INTERVAL n DAY  the date n days ago
--   DATE(dt)                  the date part of a DATETIME
--   COALESCE(x, 0)            x, or 0 when x is NULL (e.g. SUM over no rows)
--   CASE WHEN ... END         a value chosen by a condition
--   LIMIT n                   keep only the first n rows of the result
--   INTERSECT / EXCEPT        MySQL 8.0.31+ only (see section F)
-- =====================================================================
USE rxrewind;
-- MySQL Workbench turns on "safe updates" by default, which refuses an UPDATE or
-- DELETE whose WHERE does not use a key column. This file has such statements,
-- so safe updates are switched off for this session only.
SET SQL_SAFE_UPDATES = 0;

-- =====================================================================
-- A. SIMPLE QUERIES (one table)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QA1. ALL ROWS: the details of every supplier
-- RA: SUPPLIER
-- GUI: Suppliers page
-- ---------------------------------------------------------------------
SELECT * FROM SUPPLIER;

-- ---------------------------------------------------------------------
-- QA2. PROJECTION: name and phone of every patient
-- RA: π full_name, phone (PATIENT)
-- GUI: Patients page
-- ---------------------------------------------------------------------
SELECT full_name, phone
FROM PATIENT;

-- ---------------------------------------------------------------------
-- QA3. DISTINCT: the medicine categories the pharmacy sells (no duplicates)
-- RA: π category (MEDICINE)        (projection removes duplicates)
-- ---------------------------------------------------------------------
SELECT DISTINCT category
FROM MEDICINE;

-- ---------------------------------------------------------------------
-- QA4. CALCULATED ATTRIBUTE: cost of each purchase-order line
-- ---------------------------------------------------------------------
SELECT po_id, line_no, qty_ordered, unit_cost, qty_ordered * unit_cost AS line_cost
FROM PO_LINE;

-- ---------------------------------------------------------------------
-- QA5. SELECTION (comparison): prescription-only medicines
-- RA: σ requires_prescription = TRUE (MEDICINE)
-- GUI: Medicines page (Rx badge)
-- ---------------------------------------------------------------------
SELECT medicine_id, name, strength, category
FROM MEDICINE
WHERE requires_prescription = TRUE;

-- ---------------------------------------------------------------------
-- QA6. CONJUNCTIVE (AND): over-the-counter pain medicines cheaper than $4
-- RA: σ category = 'Pain & fever' ∧ requires_prescription = FALSE ∧ unit_price < 4
--       (MEDICINE ⋈ V_CURRENT_PRICE)
-- ---------------------------------------------------------------------
SELECT m.name, m.brand, p.unit_price
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
WHERE m.category = 'Pain & fever'
  AND m.requires_prescription = FALSE
  AND p.unit_price < 4.00;

-- ---------------------------------------------------------------------
-- QA7. DISJUNCTIVE (OR): batches that cannot be sold (expired OR quarantined)
-- RA: σ expiry_date <= today ∨ is_quarantined = TRUE (BATCH)
-- GUI: Batches page (filters)
-- ---------------------------------------------------------------------
SELECT batch_id, lot_number, expiry_date, is_quarantined, qty_on_hand
FROM BATCH
WHERE expiry_date <= CURDATE()
   OR is_quarantined = TRUE;

-- ---------------------------------------------------------------------
-- QA8. RANGE (BETWEEN): batches expiring in the next 30 days
-- GUI: Dashboard (expiring soon)
-- ---------------------------------------------------------------------
SELECT batch_id, lot_number, expiry_date, qty_on_hand
FROM BATCH
WHERE expiry_date BETWEEN CURDATE() AND CURDATE() + INTERVAL 30 DAY;

-- ---------------------------------------------------------------------
-- QA9. SET MEMBERSHIP (IN): sales not paid in cash
-- ---------------------------------------------------------------------
SELECT sale_id, sale_datetime, payment_method
FROM SALE
WHERE payment_method IN ('card', 'insurance');

-- ---------------------------------------------------------------------
-- QA10. PATTERN MATCHING (LIKE): every Panadol product
-- GUI: Medicines page (search box)
-- ---------------------------------------------------------------------
SELECT medicine_id, name, strength
FROM MEDICINE
WHERE name LIKE 'Panadol%';

-- ---------------------------------------------------------------------
-- QA11. NULL SEARCH (IS NULL): stock received without a purchase order
-- ---------------------------------------------------------------------
SELECT batch_id, lot_number, received_date, supplier_id
FROM BATCH
WHERE po_id IS NULL;

-- =====================================================================
-- B. SORTING
-- =====================================================================

-- ---------------------------------------------------------------------
-- QB1. ORDER BY two columns: batches of each medicine, latest expiry first
-- GUI: Batches page
-- ---------------------------------------------------------------------
SELECT medicine_id, batch_id, lot_number, expiry_date
FROM BATCH
ORDER BY medicine_id ASC, expiry_date DESC;

-- =====================================================================
-- C. AGGREGATION (COUNT, SUM, AVG, MIN, MAX, GROUP BY, HAVING)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QC1. AGGREGATES over a whole table: current prices
-- RA: ℑ COUNT medicine_id, AVG unit_price, MIN unit_price, MAX unit_price (V_CURRENT_PRICE)
-- ---------------------------------------------------------------------
SELECT COUNT(*)        AS medicines,
       AVG(unit_price) AS average_price,
       MIN(unit_price) AS cheapest,
       MAX(unit_price) AS most_expensive
FROM V_CURRENT_PRICE;

-- ---------------------------------------------------------------------
-- QC2. GROUP BY: revenue per payment method
-- RA: payment_method ℑ SUM qty_sold*unit_price (SALE ⋈ SALE_LINE)
-- ---------------------------------------------------------------------
SELECT s.payment_method, COUNT(DISTINCT s.sale_id) AS sales,
       SUM(sl.qty_sold * sl.unit_price) AS revenue
FROM SALE s
JOIN SALE_LINE sl ON sl.sale_id = s.sale_id
GROUP BY s.payment_method;

-- ---------------------------------------------------------------------
-- QC3. GROUP BY + HAVING: best-selling medicines (more than 20 units sold)
-- ---------------------------------------------------------------------
SELECT m.name, SUM(sl.qty_sold) AS units_sold
FROM SALE_LINE sl
JOIN MEDICINE m ON m.medicine_id = sl.medicine_id
GROUP BY m.name
HAVING SUM(sl.qty_sold) > 20
ORDER BY units_sold DESC;

-- =====================================================================
-- D. NESTED QUERIES (subqueries)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QD1. SCALAR SUBQUERY: medicines priced above the average price
-- ---------------------------------------------------------------------
SELECT m.name, p.unit_price
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
WHERE p.unit_price > (SELECT AVG(unit_price) FROM V_CURRENT_PRICE);

-- ---------------------------------------------------------------------
-- QD2. IN SUBQUERY: patients who bought a prescription-only medicine
-- ---------------------------------------------------------------------
SELECT full_name, phone
FROM PATIENT
WHERE patient_id IN (SELECT s.patient_id
                     FROM SALE s
                     JOIN SALE_LINE sl ON sl.sale_id = s.sale_id
                     JOIN MEDICINE m ON m.medicine_id = sl.medicine_id
                     WHERE m.requires_prescription = TRUE);

-- ---------------------------------------------------------------------
-- QD3. NOT IN SUBQUERY: medicines that were never sold
-- RA: π medicine_id, name (MEDICINE) − π medicine_id, name (MEDICINE ⋈ SALE_LINE)
-- ---------------------------------------------------------------------
SELECT medicine_id, name
FROM MEDICINE
WHERE medicine_id NOT IN (SELECT medicine_id FROM SALE_LINE);

-- ---------------------------------------------------------------------
-- QD4. ALL: medicines more expensive than every 'Pain & fever' medicine
-- ---------------------------------------------------------------------
SELECT m.name, p.unit_price
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
WHERE p.unit_price > ALL (SELECT p2.unit_price
                          FROM V_CURRENT_PRICE p2
                          JOIN MEDICINE m2 ON m2.medicine_id = p2.medicine_id
                          WHERE m2.category = 'Pain & fever');

-- ---------------------------------------------------------------------
-- QD5. ANY: medicines more expensive than at least one 'Antibiotic' medicine
-- (compare with QD4: ALL = more than every one, ANY = more than the cheapest one)
-- ---------------------------------------------------------------------
SELECT m.name, m.category, p.unit_price
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
WHERE p.unit_price > ANY (SELECT p2.unit_price
                          FROM V_CURRENT_PRICE p2
                          JOIN MEDICINE m2 ON m2.medicine_id = p2.medicine_id
                          WHERE m2.category = 'Antibiotic');

-- ---------------------------------------------------------------------
-- QD6. CORRELATED SUBQUERY: medicines priced above the average of their OWN category
-- (the inner query is re-evaluated for each outer row m)
-- ---------------------------------------------------------------------
SELECT m.name, m.category, p.unit_price
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
WHERE p.unit_price > (SELECT AVG(p2.unit_price)
                      FROM V_CURRENT_PRICE p2
                      JOIN MEDICINE m2 ON m2.medicine_id = p2.medicine_id
                      WHERE m2.category = m.category);

-- ---------------------------------------------------------------------
-- QD7. DIVISION: employees who have taken EVERY payment method
-- RA: π employee_id, payment_method (SALE) ÷ π payment_method (SALE)
-- (written in SQL by counting: as many distinct methods as exist in total)
-- ---------------------------------------------------------------------
SELECT e.full_name
FROM EMPLOYEE e
JOIN SALE s ON s.employee_id = e.employee_id
GROUP BY e.employee_id, e.full_name
HAVING COUNT(DISTINCT s.payment_method) = (SELECT COUNT(DISTINCT payment_method) FROM SALE);

-- =====================================================================
-- E. MULTI-TABLE QUERIES (joins)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QE1. SIMPLE JOIN (WHERE clause): every batch with its supplier's name
-- RA: π batch_id, lot_number, name (BATCH ⋈ BATCH.supplier_id = SUPPLIER.supplier_id SUPPLIER)
-- ---------------------------------------------------------------------
SELECT b.batch_id, b.lot_number, s.name AS supplier
FROM BATCH b, SUPPLIER s
WHERE b.supplier_id = s.supplier_id;

-- ---------------------------------------------------------------------
-- QE2. NATURAL JOIN: sales with their lines (common column: sale_id)
-- RA: SALE ⋈ SALE_LINE
-- ---------------------------------------------------------------------
SELECT sale_id, sale_datetime, line_no, medicine_id, qty_sold, unit_price
FROM SALE NATURAL JOIN SALE_LINE
WHERE sale_id <= 3;

-- ---------------------------------------------------------------------
-- QE3. JOIN of 5 tables: the latest sale lines with cashier, patient and medicine
-- GUI: Sales page / receipt
-- ---------------------------------------------------------------------
SELECT s.sale_id, s.sale_datetime, e.full_name AS cashier, p.full_name AS patient,
       m.name AS medicine, sl.qty_sold, sl.unit_price
FROM SALE s
JOIN EMPLOYEE e   ON e.employee_id = s.employee_id
LEFT JOIN PATIENT p ON p.patient_id = s.patient_id
JOIN SALE_LINE sl ON sl.sale_id = s.sale_id
JOIN MEDICINE m   ON m.medicine_id = sl.medicine_id
ORDER BY s.sale_datetime DESC
LIMIT 15;

-- ---------------------------------------------------------------------
-- QE4. LEFT OUTER JOIN: every medicine with its units sold (0 if never sold)
-- RA: MEDICINE ⟕ SALE_LINE
-- ---------------------------------------------------------------------
SELECT m.name, COALESCE(SUM(sl.qty_sold), 0) AS units_sold
FROM MEDICINE m
LEFT JOIN SALE_LINE sl ON sl.medicine_id = m.medicine_id
GROUP BY m.name
ORDER BY units_sold;

-- ---------------------------------------------------------------------
-- QE5. SELF-JOIN: ingredient interactions (INGREDIENT used twice, as a and b)
-- GUI: Ingredients page
-- ---------------------------------------------------------------------
SELECT a.name AS ingredient_a, b.name AS ingredient_b, ii.severity, ii.description
FROM INGREDIENT_INTERACTION ii
JOIN INGREDIENT a ON a.ingredient_id = ii.ingredient_a_id
JOIN INGREDIENT b ON b.ingredient_id = ii.ingredient_b_id
ORDER BY ii.severity, a.name;

-- ---------------------------------------------------------------------
-- QE6. BATCH TRACE: which lot every unit of a sale came from
-- (sale 3 drew Coumadin from two lots: first-expiry-first-out)
-- GUI: Sale receipt
-- ---------------------------------------------------------------------
SELECT slb.sale_id, slb.line_no, m.name AS medicine, b.lot_number, b.expiry_date, slb.qty_drawn
FROM SALE_LINE_BATCH slb
JOIN BATCH b    ON b.batch_id = slb.batch_id
JOIN MEDICINE m ON m.medicine_id = slb.medicine_id
WHERE slb.sale_id = 3
ORDER BY slb.line_no, b.expiry_date;

-- =====================================================================
-- F. SET OPERATIONS (UNION, INTERSECT, EXCEPT; MySQL 8.0.31+)
-- The Chapter 5 slides (p86-89) say MySQL has no INTERSECT / EXCEPT: that was
-- true before MySQL 8.0.31. On older servers write them as nested queries:
--   INTERSECT  ->  ... WHERE medicine_id IN     (SELECT medicine_id FROM SALE_LINE)
--   EXCEPT     ->  ... WHERE medicine_id NOT IN (SELECT medicine_id FROM SALE_LINE)  (as in QD3)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QF1. UNION: one phone book of patients and doctors
-- RA: π full_name, phone (PATIENT) ∪ π full_name, phone (DOCTOR)
-- ---------------------------------------------------------------------
SELECT full_name, phone, 'patient' AS kind FROM PATIENT
UNION
SELECT full_name, phone, 'doctor' FROM DOCTOR
ORDER BY full_name;

-- ---------------------------------------------------------------------
-- QF2. INTERSECT: medicines that were both ordered from a supplier AND sold
-- RA: π medicine_id (PO_LINE) ∩ π medicine_id (SALE_LINE)
-- ---------------------------------------------------------------------
SELECT medicine_id FROM PO_LINE
INTERSECT
SELECT medicine_id FROM SALE_LINE;

-- ---------------------------------------------------------------------
-- QF3. EXCEPT: medicines on a purchase order that were never sold
-- RA: π medicine_id (PO_LINE) − π medicine_id (SALE_LINE)
-- ---------------------------------------------------------------------
SELECT medicine_id FROM PO_LINE
EXCEPT
SELECT medicine_id FROM SALE_LINE;

-- =====================================================================
-- G. VIEWS (derived relations)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QG1. VIEW: stock per medicine and what must be re-ordered
-- GUI: Dashboard (low stock)
-- ---------------------------------------------------------------------
SELECT name, sellable_stock, total_stock, reorder_level
FROM V_STOCK_BY_MEDICINE
WHERE below_reorder = TRUE;

-- ---------------------------------------------------------------------
-- QG2. VIEW: medicine-to-medicine interactions derived from ingredients
-- GUI: New sale page (warnings)
-- ---------------------------------------------------------------------
SELECT medicine_1, medicine_2, ingredient_1, ingredient_2, severity
FROM V_MEDICINE_INTERACTION
WHERE severity = 'major';

-- ---------------------------------------------------------------------
-- QG3. VIEW: remaining fills of every usable prescription line
-- GUI: Prescriptions page
-- ---------------------------------------------------------------------
SELECT prescription_id, line_no, medicine_id, fills_used, fills_allowed, fills_left
FROM V_RX_LINE_FILLS
WHERE status = 'active' AND expiry_date >= CURDATE();

-- =====================================================================
-- H. PROJECT FEATURES: time travel and recall trace
-- =====================================================================

-- ---------------------------------------------------------------------
-- QH1. TIME TRAVEL: price of Panadol 500mg (id 1) 150 days ago ($3.00; today $3.50)
-- the price in force = the latest change made on or before that date
-- GUI: Time travel page
-- ---------------------------------------------------------------------
SELECT h.unit_price, h.valid_from
FROM MEDICINE_PRICE_HISTORY h
WHERE h.medicine_id = 1
  AND h.valid_from = (SELECT MAX(h2.valid_from)
                      FROM MEDICINE_PRICE_HISTORY h2
                      WHERE h2.medicine_id = 1
                        AND h2.valid_from <= CURDATE() - INTERVAL 150 DAY);

-- ---------------------------------------------------------------------
-- QH2. TIME TRAVEL for all medicines: price 100 days ago vs today
-- (correlated subquery inside the SELECT list)
-- ---------------------------------------------------------------------
SELECT m.name,
       (SELECT h.unit_price
        FROM MEDICINE_PRICE_HISTORY h
        WHERE h.medicine_id = m.medicine_id
          AND h.valid_from = (SELECT MAX(h2.valid_from)
                              FROM MEDICINE_PRICE_HISTORY h2
                              WHERE h2.medicine_id = m.medicine_id
                                AND h2.valid_from <= CURDATE() - INTERVAL 100 DAY)) AS price_100_days_ago,
       p.unit_price AS price_today
FROM MEDICINE m
JOIN V_CURRENT_PRICE p ON p.medicine_id = m.medicine_id
ORDER BY m.name;

-- ---------------------------------------------------------------------
-- QH3. TIME TRAVEL: stock of batch 4 (Coumadin) as it was 60 days ago
-- received quantity minus everything drawn up to that date
-- (CASE: 0 if the batch had not been received yet on that date)
-- GUI: Time travel page
-- ---------------------------------------------------------------------
SELECT b.batch_id, b.lot_number, b.qty_received,
       CASE WHEN b.received_date > CURDATE() - INTERVAL 60 DAY THEN 0
            ELSE b.qty_received - COALESCE((SELECT SUM(slb.qty_drawn)
                                            FROM SALE_LINE_BATCH slb
                                            JOIN SALE s ON s.sale_id = slb.sale_id
                                            WHERE slb.batch_id = b.batch_id
                                              AND DATE(s.sale_datetime) <= CURDATE() - INTERVAL 60 DAY), 0)
       END AS qty_60_days_ago,
       b.qty_on_hand AS qty_today
FROM BATCH b
WHERE b.batch_id = 4;

-- ---------------------------------------------------------------------
-- QH4. RECALL TRACE: who must be contacted for recall 1?
-- GUI: Recalls > recall #1
-- ---------------------------------------------------------------------
SELECT patient_name, patient_phone, medicine, lot_number, SUM(qty_drawn) AS units
FROM V_RECALL_TRACE
WHERE recall_id = 1 AND patient_id IS NOT NULL
GROUP BY patient_name, patient_phone, medicine, lot_number
ORDER BY patient_name;

-- =====================================================================
-- I. DATA MODIFICATION (INSERT, UPDATE, DELETE) - rolled back at the end
-- =====================================================================

-- ---------------------------------------------------------------------
-- QI1. INSERT / UPDATE / DELETE: add a patient, change a price, delete the patient
-- A price change is an INSERT into MEDICINE_PRICE_HISTORY: the old price stays
-- in the history and V_CURRENT_PRICE shows the new one.
-- GUI: every add / edit / delete form
-- ---------------------------------------------------------------------
START TRANSACTION;
INSERT INTO PATIENT (full_name, phone) VALUES ('Demo Patient', '+961 3 000 000');
SELECT * FROM PATIENT WHERE full_name = 'Demo Patient';
UPDATE PATIENT SET phone = '+961 3 111 111' WHERE full_name = 'Demo Patient';
INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by)
VALUES (1, 3.75, NOW(), 1);
SELECT * FROM V_CURRENT_PRICE WHERE medicine_id = 1;
DELETE FROM PATIENT WHERE full_name = 'Demo Patient';
ROLLBACK;

-- ---------------------------------------------------------------------
-- QI2. INSERT ... SELECT: re-order the items of purchase order 1 as a new draft order
-- (both new rows are built from SELECTs on existing rows; rolled back)
-- ---------------------------------------------------------------------
START TRANSACTION;
INSERT INTO PURCHASE_ORDER (po_id, order_date, expected_date, status, supplier_id, employee_id)
SELECT 99, CURDATE(), NULL, 'draft', supplier_id, 1
FROM PURCHASE_ORDER
WHERE po_id = 1;
INSERT INTO PO_LINE (po_id, line_no, medicine_id, qty_ordered, unit_cost)
SELECT 99, line_no, medicine_id, qty_ordered, unit_cost
FROM PO_LINE
WHERE po_id = 1;
SELECT * FROM PO_LINE WHERE po_id = 99;
ROLLBACK;

-- =====================================================================
-- J. CONSTRAINTS AT WORK (each statement is REJECTED by the database)
-- =====================================================================

-- ---------------------------------------------------------------------
-- QJ1. REJECTED BY THE DATABASE: FOREIGN KEY, CHECK and WITH CHECK OPTION
-- GUI: friendly error messages in the forms
-- ---------------------------------------------------------------------
START TRANSACTION;
-- FK (ON DELETE NO ACTION): medicine 1 has batches and sales
-- Expected: ERROR 1451 Cannot delete or update a parent row
DELETE FROM MEDICINE WHERE medicine_id = 1;
-- CHECK: a price can never be negative
-- Expected: ERROR 3819 Check constraint 'chk_price_history_unit_price' is violated
INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by)
VALUES (1, -1.00, NOW(), 1);
-- CHECK: an interaction pair must be stored with a < b
-- Expected: ERROR 3819 Check constraint 'chk_interaction_order' is violated
INSERT INTO INGREDIENT_INTERACTION (ingredient_a_id, ingredient_b_id, severity) VALUES (4, 3, 'major');
-- CHECK: stock can never go negative
-- Expected: ERROR 3819 Check constraint 'chk_batch_qty_on_hand' is violated
UPDATE BATCH SET qty_on_hand = -5 WHERE batch_id = 2;
-- COMPOSITE FK: prescription #1 line 1 is for Coumadin (9), not Lipitor (16)
-- Expected: ERROR 1452 Cannot add or update a child row ... fk_sale_line_rx_line
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no)
VALUES (1, 99, 16, 1, 18.90, 1, 1);
-- COMPOSITE FK: a sale line may only draw from a batch of ITS medicine
-- (sale 1 line 1 is Panadol, batch 2 is Advil)
-- Expected: ERROR 1452 Cannot add or update a child row ... fk_slb_batch
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES (1, 1, 2, 1, 1);
-- WITH CHECK OPTION: a batch cannot be quarantined THROUGH the sellable-batch view
-- Expected: ERROR 1369 CHECK OPTION failed 'rxrewind.V_SELLABLE_BATCH'
UPDATE V_SELLABLE_BATCH SET is_quarantined = TRUE WHERE batch_id = 2;
ROLLBACK;

-- =====================================================================
-- K. TRANSACTION
-- =====================================================================

-- ---------------------------------------------------------------------
-- QK1. TRANSACTION: a sale that fails midway is rolled back completely
-- Line 1 (2 Panadol from batch 12) works; line 2 tries to take 999 Advil from
-- batch 2, which breaks the CHECK on qty_on_hand. ROLLBACK undoes everything:
-- the sale, its first line and the stock decrement of batch 12.
-- GUI: New sale page (Complete sale)
-- ---------------------------------------------------------------------
SELECT qty_on_hand AS batch_12_before FROM BATCH WHERE batch_id = 12;
START TRANSACTION;
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id)
VALUES (999, NOW(), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price) VALUES (999, 1, 1, 2, 3.50);
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES (999, 1, 12, 1, 2);
UPDATE V_SELLABLE_BATCH SET qty_on_hand = qty_on_hand - 2 WHERE batch_id = 12;
SELECT qty_on_hand AS batch_12_inside_transaction FROM BATCH WHERE batch_id = 12;
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price) VALUES (999, 2, 5, 999, 5.50);
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES (999, 2, 2, 5, 999);
-- Expected: ERROR 3819 Check constraint 'chk_batch_qty_on_hand' is violated
UPDATE V_SELLABLE_BATCH SET qty_on_hand = qty_on_hand - 999 WHERE batch_id = 2;
ROLLBACK;
SELECT qty_on_hand AS batch_12_after_rollback FROM BATCH WHERE batch_id = 12;
SELECT COUNT(*) AS sales_with_id_999 FROM SALE WHERE sale_id = 999;
