-- =====================================================================
-- RxRewind - 02_views.sql                         (COE 418, Ch. 4 and 6)
-- Views = derived relations: they store no data, they are recomputed from
-- the base tables every time they are queried (always up to date).
-- The application reads them for prices, stock, warnings and recalls.
--
-- MySQL helper functions used here (one line each):
--   NOW() / CURDATE()     current date-time / current date
--   DATEDIFF(d1, d2)      number of days from d2 to d1
--   COALESCE(x, 0)        x, or 0 when x is NULL (e.g. SUM over no rows)
-- =====================================================================
USE rxrewind;

-- ---------------------------------------------------------------------
-- V_CURRENT_PRICE: the price in force right now for every medicine.
-- It is the history row with the latest valid_from that is not in the future.
-- (correlated subquery: the inner query depends on the outer row h)
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_CURRENT_PRICE (medicine_id, unit_price, valid_from) AS
SELECT h.medicine_id, h.unit_price, h.valid_from
FROM MEDICINE_PRICE_HISTORY h
WHERE h.valid_from = (SELECT MAX(h2.valid_from)
                      FROM MEDICINE_PRICE_HISTORY h2
                      WHERE h2.medicine_id = h.medicine_id
                        AND h2.valid_from <= NOW());

-- ---------------------------------------------------------------------
-- V_SELLABLE_BATCH: batches that may be sold (not quarantined, not expired).
-- Updatable view (one table, plain columns, no DISTINCT / GROUP BY).
-- WITH CHECK OPTION: an UPDATE or INSERT made THROUGH this view is rejected
-- if the row would no longer be sellable, e.g. setting is_quarantined = TRUE
-- here fails; quarantining is done on BATCH itself by the recall process.
-- The point of sale picks batches from here (first-expiry-first-out) and
-- decrements qty_on_hand through it.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_SELLABLE_BATCH AS
SELECT batch_id, lot_number, medicine_id, received_date, expiry_date,
       qty_received, qty_on_hand, is_quarantined
FROM BATCH
WHERE is_quarantined = FALSE
  AND expiry_date > CURDATE()
WITH CHECK OPTION;

-- ---------------------------------------------------------------------
-- V_STOCK_BY_MEDICINE: stock per medicine (LEFT JOIN keeps medicines with no
-- batch at all). sellable_stock counts only non-expired, non-quarantined lots.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_STOCK_BY_MEDICINE AS
SELECT m.medicine_id, m.barcode, m.name, m.brand, m.strength, m.category,
       m.reorder_level,
       COALESCE(SUM(CASE WHEN b.is_quarantined = FALSE AND b.expiry_date > CURDATE()
                         THEN b.qty_on_hand ELSE 0 END), 0)         AS sellable_stock,
       COALESCE(SUM(b.qty_on_hand), 0)                              AS total_stock,
       COALESCE(SUM(CASE WHEN b.is_quarantined = FALSE AND b.expiry_date > CURDATE()
                         THEN b.qty_on_hand ELSE 0 END), 0)
           < m.reorder_level                                        AS below_reorder
FROM MEDICINE m
LEFT JOIN BATCH b ON b.medicine_id = m.medicine_id
GROUP BY m.medicine_id, m.barcode, m.name, m.brand, m.strength, m.category, m.reorder_level;

-- ---------------------------------------------------------------------
-- V_EXPIRING_SOON: lots still on the shelf that expire within 60 days.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_EXPIRING_SOON AS
SELECT b.batch_id, b.lot_number, m.medicine_id, m.name AS medicine, b.expiry_date,
       DATEDIFF(b.expiry_date, CURDATE()) AS days_left,
       b.qty_on_hand, b.is_quarantined
FROM BATCH b
JOIN MEDICINE m ON m.medicine_id = b.medicine_id
WHERE b.qty_on_hand > 0
  AND DATEDIFF(b.expiry_date, CURDATE()) BETWEEN 0 AND 60;

-- ---------------------------------------------------------------------
-- V_MEDICINE_INTERACTION: interactions are stored ONCE per ingredient pair;
-- this view derives them for every pair of medicines containing those
-- ingredients. Each medicine pair appears once (medicine_1_id < medicine_2_id).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_MEDICINE_INTERACTION AS
SELECT m1.medicine_id AS medicine_1_id, m1.name AS medicine_1,
       m2.medicine_id AS medicine_2_id, m2.name AS medicine_2,
       i1.name AS ingredient_1, i2.name AS ingredient_2,
       ii.severity, ii.description
FROM MEDICINE_INGREDIENT mi1
JOIN MEDICINE_INGREDIENT mi2 ON mi1.medicine_id < mi2.medicine_id
JOIN INGREDIENT_INTERACTION ii
     ON (ii.ingredient_a_id = mi1.ingredient_id AND ii.ingredient_b_id = mi2.ingredient_id)
     OR (ii.ingredient_a_id = mi2.ingredient_id AND ii.ingredient_b_id = mi1.ingredient_id)
JOIN MEDICINE m1   ON m1.medicine_id = mi1.medicine_id
JOIN MEDICINE m2   ON m2.medicine_id = mi2.medicine_id
JOIN INGREDIENT i1 ON i1.ingredient_id = mi1.ingredient_id
JOIN INGREDIENT i2 ON i2.ingredient_id = mi2.ingredient_id;

-- ---------------------------------------------------------------------
-- V_DUPLICATE_INGREDIENT: two different products with the same active
-- ingredient (risk of a double dose). Self-join of MEDICINE_INGREDIENT.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_DUPLICATE_INGREDIENT AS
SELECT m1.medicine_id AS medicine_1_id, m1.name AS medicine_1,
       m2.medicine_id AS medicine_2_id, m2.name AS medicine_2,
       i.ingredient_id, i.name AS ingredient
FROM MEDICINE_INGREDIENT mi1
JOIN MEDICINE_INGREDIENT mi2 ON mi2.ingredient_id = mi1.ingredient_id
                            AND mi1.medicine_id < mi2.medicine_id
JOIN MEDICINE m1  ON m1.medicine_id = mi1.medicine_id
JOIN MEDICINE m2  ON m2.medicine_id = mi2.medicine_id
JOIN INGREDIENT i ON i.ingredient_id = mi1.ingredient_id;

-- ---------------------------------------------------------------------
-- V_RX_LINE_FILLS: how much of each prescription line is used up.
-- fills_used = sale lines dispensed against it; fills_allowed = 1 + refills.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_RX_LINE_FILLS AS
SELECT p.prescription_id, pl.line_no, pl.medicine_id, p.patient_id, p.doctor_id,
       p.status, p.issue_date, p.expiry_date,
       pl.qty_prescribed, pl.dosage_instructions, pl.refills_allowed,
       pl.refills_allowed + 1                       AS fills_allowed,
       COUNT(sl.sale_id)                            AS fills_used,
       pl.refills_allowed + 1 - COUNT(sl.sale_id)   AS fills_left
FROM PRESCRIPTION p
JOIN PRESCRIPTION_LINE pl ON pl.prescription_id = p.prescription_id
LEFT JOIN SALE_LINE sl    ON sl.prescription_id = pl.prescription_id
                         AND sl.rx_line_no = pl.line_no
GROUP BY p.prescription_id, pl.line_no, pl.medicine_id, p.patient_id, p.doctor_id,
         p.status, p.issue_date, p.expiry_date,
         pl.qty_prescribed, pl.dosage_instructions, pl.refills_allowed;

-- ---------------------------------------------------------------------
-- V_RECALL_TRACE: "who must we contact?"
-- recall -> recalled batches -> sale draws -> sale -> patient.
-- LEFT JOIN on PATIENT keeps anonymous sales (patient = NULL).
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW V_RECALL_TRACE AS
SELECT r.recall_id, r.reason, r.severity, r.status AS recall_status, r.recall_date,
       b.batch_id, b.lot_number, m.medicine_id, m.name AS medicine,
       s.sale_id, s.sale_datetime, slb.qty_drawn,
       p.patient_id, p.full_name AS patient_name, p.phone AS patient_phone
FROM RECALL r
JOIN RECALL_BATCH rb     ON rb.recall_id = r.recall_id
JOIN BATCH b             ON b.batch_id = rb.batch_id
JOIN MEDICINE m          ON m.medicine_id = b.medicine_id
JOIN SALE_LINE_BATCH slb ON slb.batch_id = b.batch_id
JOIN SALE s              ON s.sale_id = slb.sale_id
LEFT JOIN PATIENT p      ON p.patient_id = s.patient_id;
