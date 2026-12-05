-- =====================================================================
-- RxRewind - 04_seed.sql                              (COE 418, Chapter 5)
-- Sample data for a small Lebanese pharmacy, written as plain INSERTs.
--
-- Dates are written relative to today, so "expired", "expiring soon" and
-- "today's sales" stay meaningful whenever the seed is loaded:
--   CURDATE() - INTERVAL 30 DAY        = the date 30 days ago
--   TIMESTAMP(<date>, '10:15:00')      = that date at 10:15
-- Ids are written explicitly so the foreign keys are easy to follow.
--
-- The data was prepared with the same rules the application applies:
-- prices change over time (MEDICINE_PRICE_HISTORY), each sale line stores
-- the price in force at the time of the sale, stock is drawn from the batch
-- that expires first (FEFO), and prescription limits are respected.
--
-- Demo logins:  owner / owner123   (role owner)
--               staff / staff123   (role staff)
-- =====================================================================
USE rxrewind;
-- MySQL Workbench turns on "safe updates" by default, which refuses an UPDATE or
-- DELETE whose WHERE does not use a key column. This file has such statements,
-- so safe updates are switched off for this session only.
SET SQL_SAFE_UPDATES = 0;

START TRANSACTION;

-- ---------------------------------------------------------------------
-- Employees (passwords are hashed by the application, never stored in clear)
-- ---------------------------------------------------------------------
INSERT INTO EMPLOYEE (employee_id, full_name, username, password_hash, role, hire_date, is_active) VALUES
(1, 'Rania Haddad', 'owner',
 'pbkdf2:sha256:1000000$9XlyBglvmeYyxuPo$2d7095dad4666cb38d87433b5395e4df56673557f483f5d899a5b2b09ffb9058',
 'owner', '2015-03-01', TRUE),
(2, 'Karim Nassar', 'staff',
 'pbkdf2:sha256:1000000$FZp3L5D5kwCZun2C$f13372d2eb4442292f11a0f1c2b0c3b1b1823f6a96ae872751eb06ad6e427dd7',
 'staff', '2022-09-15', TRUE);

INSERT INTO SUPPLIER (supplier_id, name, phone, address) VALUES
(1, 'Mersaco S.A.L.', '+961 1 512 300', 'Sin El Fil, Beirut'),
(2, 'Pharmaline S.A.L.', '+961 1 683 400', 'Mkalles Industrial Zone, Metn'),
(3, 'Benta Pharma Industries', '+961 4 981 800', 'Dbayeh, Metn'),
(4, 'Algorithm S.A.L.', '+961 9 233 720', 'Zouk Mosbeh, Keserwan');

-- ---------------------------------------------------------------------
-- Ingredients and their known interactions (each pair once, a < b)
-- ---------------------------------------------------------------------
INSERT INTO INGREDIENT (ingredient_id, name) VALUES
(1, 'Paracetamol'),
(2, 'Ibuprofen'),
(3, 'Aspirin'),
(4, 'Warfarin'),
(5, 'Amoxicillin'),
(6, 'Clavulanic acid'),
(7, 'Omeprazole'),
(8, 'Metformin'),
(9, 'Atorvastatin'),
(10, 'Clarithromycin'),
(11, 'Loratadine'),
(12, 'Pseudoephedrine'),
(13, 'Caffeine'),
(15, 'Amlodipine'),
(16, 'Ascorbic acid');

INSERT INTO INGREDIENT_INTERACTION (ingredient_a_id, ingredient_b_id, severity, description) VALUES
(1, 4, 'moderate', 'Regular paracetamol use can raise INR in patients on warfarin; monitor if used more than a few days.'),
(2, 3, 'moderate', 'Ibuprofen can block the heart-protective effect of low-dose aspirin and adds stomach bleeding risk.'),
(2, 4, 'major', 'NSAID with an anticoagulant: high risk of serious bleeding.'),
(3, 4, 'major', 'Aspirin with warfarin greatly increases bleeding risk; only under doctor supervision.'),
(9, 10, 'major', 'Clarithromycin raises atorvastatin levels: risk of severe muscle damage (rhabdomyolysis).'),
(10, 15, 'moderate', 'Clarithromycin can raise amlodipine levels: low blood pressure and ankle swelling.'),
(12, 13, 'minor', 'Additive stimulant effect: nervousness, insomnia, fast heartbeat.');

-- ---------------------------------------------------------------------
-- Medicines and their composition
-- ---------------------------------------------------------------------
INSERT INTO MEDICINE (medicine_id, barcode, name, brand, dosage_form, strength, category,
                      requires_prescription, reorder_level) VALUES
(1, '5281001000011', 'Panadol 500mg', 'GSK', 'tablet', '500 mg', 'Pain & fever', FALSE, 30),
(2, '5281001000028', 'Panadol Extra', 'GSK', 'tablet', '500/65 mg', 'Pain & fever', FALSE, 20),
(3, '5281001000035', 'Adol 500mg', 'Julphar', 'tablet', '500 mg', 'Pain & fever', FALSE, 20),
(4, '5281001000042', 'Doliprane 1000mg', 'Sanofi', 'tablet', '1000 mg', 'Pain & fever', FALSE, 15),
(5, '5281001000059', 'Advil 200mg', 'Pfizer', 'tablet', '200 mg', 'Pain & fever', FALSE, 20),
(7, '5281001000073', 'Aspirin Protect 100mg', 'Bayer', 'tablet', '100 mg', 'Heart', FALSE, 15),
(9, '5281001000097', 'Coumadin 5mg', 'BMS', 'tablet', '5 mg', 'Heart', TRUE, 10),
(10, '5281001000103', 'Augmentin 1g', 'GSK', 'tablet', '875/125 mg', 'Antibiotic', TRUE, 10),
(11, '5281001000110', 'Amoxil 500mg', 'GSK', 'capsule', '500 mg', 'Antibiotic', TRUE, 10),
(12, '5281001000127', 'Klacid 500mg', 'Abbott', 'tablet', '500 mg', 'Antibiotic', TRUE, 5),
(13, '5281001000134', 'Losec 20mg', 'AstraZeneca', 'capsule', '20 mg', 'Stomach', TRUE, 10),
(14, '5281001000141', 'Omeprazole Pharmaline 20mg', 'Pharmaline', 'capsule', '20 mg', 'Stomach', TRUE, 10),
(15, '5281001000158', 'Glucophage 850mg', 'Merck', 'tablet', '850 mg', 'Diabetes', TRUE, 15),
(16, '5281001000165', 'Lipitor 20mg', 'Pfizer', 'tablet', '20 mg', 'Cholesterol', TRUE, 10),
(18, '5281001000189', 'Claritine 10mg', 'Bayer', 'tablet', '10 mg', 'Allergy', FALSE, 15),
(24, '5281001000240', 'Amlor 10mg', 'Pfizer', 'capsule', '10 mg', 'Heart', TRUE, 5),
(25, '5281001000257', 'Panadol Cold & Flu', 'GSK', 'tablet', '500/30/25 mg', 'Cold & flu', FALSE, 10),
(26, '5281001000264', 'Redoxon 1000mg', 'Bayer', 'effervescent', '1000 mg', 'Vitamins', FALSE, 10);

INSERT INTO MEDICINE_INGREDIENT (medicine_id, ingredient_id, amount_mg) VALUES
(1, 1, 500), (2, 1, 500), (2, 13, 65), (3, 1, 500), (4, 1, 1000),
(5, 2, 200), (7, 3, 100), (9, 4, 5),
(10, 5, 875), (10, 6, 125), (11, 5, 500), (12, 10, 500), (13, 7, 20),
(14, 7, 20), (15, 8, 850), (16, 9, 20), (18, 11, 10),
(24, 15, 10), (25, 1, 500), (25, 12, 30), (25, 13, 25),
(26, 16, 1000);

-- ---------------------------------------------------------------------
-- Price history: every medicine got its first price a year ago; some
-- prices changed later. The current price is the most recent row.
-- (changed_by = 1: the owner sets the prices)
-- ---------------------------------------------------------------------
INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by) VALUES
(1, 3.00, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(2, 4.25, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(3, 2.75, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(4, 3.90, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(5, 4.90, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(7, 4.20, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(9, 9.75, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(10, 13.00, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(11, 7.25, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(12, 16.80, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(13, 12.40, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(14, 6.90, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(15, 5.20, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(16, 17.50, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(18, 5.80, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(24, 13.20, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(25, 5.75, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1),
(26, 6.50, TIMESTAMP(CURDATE() - INTERVAL 365 DAY, '08:00:00'), 1);

-- price changes (oldest first)
INSERT INTO MEDICINE_PRICE_HISTORY (medicine_id, unit_price, valid_from, changed_by) VALUES
(10, 13.75, TIMESTAMP(CURDATE() - INTERVAL 150 DAY, '08:00:00'), 1),   -- Augmentin 1g
(1, 3.50, TIMESTAMP(CURDATE() - INTERVAL 120 DAY, '08:00:00'), 1),   -- Panadol 500mg
(16, 18.90, TIMESTAMP(CURDATE() - INTERVAL 100 DAY, '08:00:00'), 1),   -- Lipitor 20mg
(5, 5.50, TIMESTAMP(CURDATE() - INTERVAL 90 DAY, '08:00:00'), 1),   -- Advil 200mg
(15, 5.60, TIMESTAMP(CURDATE() - INTERVAL 75 DAY, '08:00:00'), 1),   -- Glucophage 850mg
(9, 9.25, TIMESTAMP(CURDATE() - INTERVAL 60 DAY, '08:00:00'), 1),   -- Coumadin 5mg
(10, 14.50, TIMESTAMP(CURDATE() - INTERVAL 45 DAY, '08:00:00'), 1),   -- Augmentin 1g
(18, 6.20, TIMESTAMP(CURDATE() - INTERVAL 30 DAY, '08:00:00'), 1);   -- Claritine 10mg

-- ---------------------------------------------------------------------
-- Patients and doctors
-- ---------------------------------------------------------------------
INSERT INTO PATIENT (patient_id, full_name, phone) VALUES
(1, 'Georges Khoury', '+961 3 214 567'),
(2, 'Maya Saad', '+961 70 335 812'),
(3, 'Ali Hamdan', '+961 71 908 443'),
(4, 'Nour El Hajj', '+961 76 521 390'),
(5, 'Elie Abi Nader', '+961 3 778 105'),
(6, 'Fatima Zein', '+961 81 640 227'),
(9, 'Hassan Moussa', '+961 71 287 650'),
(10, 'Rita Gemayel', '+961 76 803 114');

INSERT INTO DOCTOR (doctor_id, full_name, phone) VALUES
(1, 'Dr. Samir Aoun', '+961 1 345 678'),
(2, 'Dr. Hala Itani', '+961 1 802 334'),
(3, 'Dr. Fadi Karam', '+961 9 221 457'),
(4, 'Dr. Mona Sleiman', '+961 5 467 120'),
(5, 'Dr. Walid Chehab', '+961 1 612 905');

-- ---------------------------------------------------------------------
-- Purchase orders and their lines
-- ---------------------------------------------------------------------
INSERT INTO PURCHASE_ORDER (po_id, order_date, expected_date, status, supplier_id, employee_id) VALUES
(1, CURDATE() - INTERVAL 200 DAY, CURDATE() - INTERVAL 190 DAY, 'received', 1, 1),   -- fully received
(2, CURDATE() - INTERVAL 130 DAY, CURDATE() - INTERVAL 124 DAY, 'received', 2, 1),   -- fully received
(4, CURDATE() - INTERVAL 12 DAY, CURDATE() + INTERVAL 3 DAY, 'sent', 1, 1),   -- waiting for delivery
(5, CURDATE() - INTERVAL 2 DAY, NULL, 'draft', 4, 2),   -- not sent yet
(6, CURDATE() - INTERVAL 90 DAY, CURDATE() - INTERVAL 80 DAY, 'cancelled', 2, 1);   -- cancelled

INSERT INTO PO_LINE (po_id, line_no, medicine_id, qty_ordered, unit_cost) VALUES
(1, 1, 1, 200, 2.10),
(1, 2, 5, 100, 3.30),
(1, 3, 10, 60, 9.80),
(1, 4, 9, 120, 6.10),
(2, 1, 14, 80, 3.90),
(2, 2, 3, 120, 1.60),
(2, 3, 18, 50, 3.80),
(4, 1, 12, 30, 11.20),
(4, 2, 16, 40, 12.60),
(4, 3, 9, 30, 6.10),
(5, 1, 25, 50, 3.60),
(6, 1, 13, 20, 8.10);

-- ---------------------------------------------------------------------
-- Batches. qty_on_hand starts equal to qty_received; it is reduced by the
-- sales further down (UPDATE at the end of this file).
-- Batches 1-7 were received against a purchase order (po_id, po_line_no).
-- ---------------------------------------------------------------------
INSERT INTO BATCH (batch_id, lot_number, received_date, expiry_date, qty_received, qty_on_hand,
                   unit_cost, medicine_id, supplier_id, po_id, po_line_no) VALUES
(1, 'PND-2405A', CURDATE() - INTERVAL 192 DAY, CURDATE() + INTERVAL 30 DAY, 200, 200, 2.10, 1, 1, 1, 1),
(2, 'ADV-24117', CURDATE() - INTERVAL 192 DAY, CURDATE() + INTERVAL 400 DAY, 100, 100, 3.30, 5, 1, 1, 2),
(3, 'AUG-0924', CURDATE() - INTERVAL 192 DAY, CURDATE() + INTERVAL 150 DAY, 60, 60, 9.80, 10, 1, 1, 3),
(4, 'CMD-5531', CURDATE() - INTERVAL 192 DAY, CURDATE() + INTERVAL 210 DAY, 120, 120, 6.10, 9, 1, 1, 4),
(5, 'OMP-PL-2311', CURDATE() - INTERVAL 125 DAY, CURDATE() + INTERVAL 500 DAY, 80, 80, 3.90, 14, 2, 2, 1),
(6, 'ADL-77812', CURDATE() - INTERVAL 125 DAY, CURDATE() + INTERVAL 45 DAY, 120, 120, 1.60, 3, 2, 2, 2),
(7, 'CLR-3390', CURDATE() - INTERVAL 125 DAY, CURDATE() + INTERVAL 300 DAY, 50, 50, 3.80, 18, 2, 2, 3),
(11, 'PND-2311C', CURDATE() - INTERVAL 260 DAY, CURDATE() - INTERVAL 15 DAY, 24, 24, 2.00, 1, 1, NULL, NULL),   -- expired
(12, 'PND-2506B', CURDATE() - INTERVAL 40 DAY, CURDATE() + INTERVAL 520 DAY, 150, 150, 2.20, 1, 1, NULL, NULL),
(13, 'PNX-4410', CURDATE() - INTERVAL 180 DAY, CURDATE() + INTERVAL 240 DAY, 80, 80, 2.90, 2, 1, NULL, NULL),
(14, 'ADL-66102', CURDATE() - INTERVAL 280 DAY, CURDATE() - INTERVAL 40 DAY, 18, 18, 1.50, 3, 2, NULL, NULL),   -- expired
(15, 'DLP-9031', CURDATE() - INTERVAL 160 DAY, CURDATE() + INTERVAL 380 DAY, 60, 60, 2.60, 4, 4, NULL, NULL),
(16, 'ADV-23090', CURDATE() - INTERVAL 330 DAY, CURDATE() + INTERVAL 20 DAY, 12, 12, 3.20, 5, 1, NULL, NULL),   -- expiring soon
(17, 'ASP-P-7710', CURDATE() - INTERVAL 170 DAY, CURDATE() + INTERVAL 330 DAY, 90, 90, 2.70, 7, 4, NULL, NULL),
(19, 'CMD-5102', CURDATE() - INTERVAL 300 DAY, CURDATE() - INTERVAL 5 DAY, 10, 10, 6.00, 9, 1, NULL, NULL),   -- expired
(20, 'AUG-1124', CURDATE() - INTERVAL 50 DAY, CURDATE() + INTERVAL 330 DAY, 40, 40, 10.10, 10, 1, NULL, NULL),
(21, 'AMX-3381', CURDATE() - INTERVAL 150 DAY, CURDATE() + INTERVAL 200 DAY, 60, 60, 4.60, 11, 3, NULL, NULL),
(22, 'KLC-1180', CURDATE() - INTERVAL 200 DAY, CURDATE() - INTERVAL 30 DAY, 15, 15, 11.00, 12, 3, NULL, NULL),   -- expired
(23, 'LSC-2209', CURDATE() - INTERVAL 140 DAY, CURDATE() + INTERVAL 400 DAY, 30, 30, 8.10, 13, 2, NULL, NULL),
(24, 'GLU-8841', CURDATE() - INTERVAL 190 DAY, CURDATE() + INTERVAL 250 DAY, 120, 120, 3.40, 15, 3, NULL, NULL),
(25, 'GLU-9012', CURDATE() - INTERVAL 100 DAY, CURDATE() + INTERVAL 700 DAY, 150, 150, 3.50, 15, 3, NULL, NULL),
(26, 'LPT-6650', CURDATE() - INTERVAL 210 DAY, CURDATE() + INTERVAL 90 DAY, 66, 66, 12.40, 16, 1, NULL, NULL),
(27, 'CLR-2981', CURDATE() - INTERVAL 260 DAY, CURDATE() - INTERVAL 10 DAY, 16, 16, 3.70, 18, 2, NULL, NULL),   -- expired
(32, 'AML-1033', CURDATE() - INTERVAL 120 DAY, CURDATE() + INTERVAL 35 DAY, 8, 8, 8.60, 24, 2, NULL, NULL),   -- expiring soon
(33, 'PCF-6021', CURDATE() - INTERVAL 95 DAY, CURDATE() + INTERVAL 260 DAY, 45, 45, 3.60, 25, 4, NULL, NULL),
(34, 'RDX-4410', CURDATE() - INTERVAL 60 DAY, CURDATE() + INTERVAL 400 DAY, 30, 30, 4.10, 26, 4, NULL, NULL),
(37, 'OMP-PL-2207', CURDATE() - INTERVAL 270 DAY, CURDATE() + INTERVAL 40 DAY, 25, 25, 3.80, 14, 2, NULL, NULL),   -- expiring soon
(39, 'AMX-2950', CURDATE() - INTERVAL 260 DAY, CURDATE() + INTERVAL 25 DAY, 15, 15, 4.50, 11, 3, NULL, NULL),   -- expiring soon
(40, 'PNX-3981', CURDATE() - INTERVAL 290 DAY, CURDATE() - INTERVAL 25 DAY, 10, 10, 2.80, 2, 1, NULL, NULL);   -- expired

-- ---------------------------------------------------------------------
-- Prescriptions (header) and their lines
-- ---------------------------------------------------------------------
INSERT INTO PRESCRIPTION (prescription_id, issue_date, expiry_date, status, patient_id, doctor_id) VALUES
(1, CURDATE() - INTERVAL 160 DAY, CURDATE() + INTERVAL 200 DAY, 'active', 1, 1),   -- Georges: warfarin + statin (2 lines)
(2, CURDATE() - INTERVAL 8 DAY, CURDATE() + INTERVAL 22 DAY, 'active', 2, 2),
(3, CURDATE() - INTERVAL 15 DAY, CURDATE() + INTERVAL 15 DAY, 'active', 3, 3),
(4, CURDATE() - INTERVAL 150 DAY, CURDATE() + INTERVAL 215 DAY, 'active', 4, 4),
(6, CURDATE() - INTERVAL 90 DAY, CURDATE() + INTERVAL 90 DAY, 'active', 6, 2),
(9, CURDATE() - INTERVAL 40 DAY, CURDATE() - INTERVAL 10 DAY, 'active', 9, 4),   -- expired, never filled
(10, CURDATE() - INTERVAL 45 DAY, CURDATE() + INTERVAL 135 DAY, 'cancelled', 10, 5),   -- cancelled by the doctor
(11, CURDATE() - INTERVAL 10 DAY, CURDATE() + INTERVAL 170 DAY, 'active', 5, 1);   -- not filled yet

INSERT INTO PRESCRIPTION_LINE (prescription_id, line_no, medicine_id, qty_prescribed,
                               dosage_instructions, refills_allowed) VALUES
(1, 1, 9, 28, '1 tablet daily in the evening; monitor INR monthly', 5),
(1, 2, 16, 30, '1 tablet daily at bedtime', 3),
(2, 1, 10, 14, '1 tablet every 12 hours for 7 days, with food', 0),
(3, 1, 11, 21, '1 capsule every 8 hours for 7 days', 0),
(4, 1, 15, 60, '1 tablet twice daily with meals', 5),
(6, 1, 14, 28, '1 capsule before breakfast', 2),
(9, 1, 12, 14, '1 tablet every 12 hours for 7 days', 0),
(10, 1, 13, 28, 'Switched to generic omeprazole by the doctor', 1),
(11, 1, 24, 30, '1 capsule every morning', 2);

-- ---------------------------------------------------------------------
-- Sales (oldest first). For each sale: the SALE row, its SALE_LINEs
-- (price snapshot, prescription line if any) and the SALE_LINE_BATCH rows
-- saying which lot every unit came from.
-- ---------------------------------------------------------------------
-- Sale 1: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(1, TIMESTAMP(CURDATE() - INTERVAL 180 DAY, '10:15:00'), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(1, 1, 1, 2, 3.00, NULL, NULL),   -- Panadol 500mg x2
(1, 2, 2, 1, 4.25, NULL, NULL);   -- Panadol Extra x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(1, 1, 11, 1, 2),
(1, 2, 40, 2, 1);

-- Sale 2: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(2, TIMESTAMP(CURDATE() - INTERVAL 170 DAY, '17:40:00'), 'card', 1, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(2, 1, 5, 1, 4.90, NULL, NULL);   -- Advil 200mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(2, 1, 16, 5, 1);

-- Sale 3: Georges Khoury
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(3, TIMESTAMP(CURDATE() - INTERVAL 158 DAY, '09:30:00'), 'insurance', 1, 1);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(3, 1, 9, 28, 9.75, 1, 1),   -- Coumadin 5mg x28 (prescription #1 line 1)
(3, 2, 16, 30, 17.50, 1, 2);   -- Lipitor 20mg x30 (prescription #1 line 2)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(3, 1, 19, 9, 10),
(3, 1, 4, 9, 18),
(3, 2, 26, 16, 30);

-- Sale 4: Nour El Hajj
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(4, TIMESTAMP(CURDATE() - INTERVAL 150 DAY, '12:05:00'), 'cash', 2, 4);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(4, 1, 15, 60, 5.20, 4, 1);   -- Glucophage 850mg x60 (prescription #4 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(4, 1, 24, 15, 60);

-- Sale 6: Georges Khoury
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(6, TIMESTAMP(CURDATE() - INTERVAL 128 DAY, '11:00:00'), 'card', 1, 1);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(6, 1, 9, 28, 9.75, 1, 1),   -- Coumadin 5mg x28 (prescription #1 line 1)
(6, 2, 7, 1, 4.20, NULL, NULL);   -- Aspirin Protect 100mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(6, 1, 4, 9, 28),
(6, 2, 17, 7, 1);

-- Sale 7: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(7, TIMESTAMP(CURDATE() - INTERVAL 125 DAY, '15:45:00'), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(7, 1, 1, 3, 3.00, NULL, NULL),   -- Panadol 500mg x3
(7, 2, 3, 2, 2.75, NULL, NULL);   -- Adol 500mg x2
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(7, 1, 11, 1, 3),
(7, 2, 14, 3, 2);

-- Sale 8: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(8, TIMESTAMP(CURDATE() - INTERVAL 118 DAY, '10:30:00'), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(8, 1, 1, 2, 3.50, NULL, NULL),   -- Panadol 500mg x2
(8, 2, 18, 1, 5.80, NULL, NULL);   -- Claritine 10mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(8, 1, 11, 1, 2),
(8, 2, 27, 18, 1);

-- Sale 11: Georges Khoury
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(11, TIMESTAMP(CURDATE() - INTERVAL 98 DAY, '09:50:00'), 'insurance', 1, 1);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(11, 1, 9, 28, 9.75, 1, 1),   -- Coumadin 5mg x28 (prescription #1 line 1)
(11, 2, 16, 30, 18.90, 1, 2);   -- Lipitor 20mg x30 (prescription #1 line 2)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(11, 1, 4, 9, 28),
(11, 2, 26, 16, 30);

-- Sale 12: Nour El Hajj
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(12, TIMESTAMP(CURDATE() - INTERVAL 95 DAY, '13:15:00'), 'cash', 2, 4);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(12, 1, 15, 60, 5.20, 4, 1);   -- Glucophage 850mg x60 (prescription #4 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(12, 1, 24, 15, 60);

-- Sale 13: Fatima Zein
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(13, TIMESTAMP(CURDATE() - INTERVAL 88 DAY, '11:40:00'), 'card', 2, 6);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(13, 1, 14, 28, 6.90, 6, 1);   -- Omeprazole Pharmaline 20mg x28 (prescription #6 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(13, 1, 37, 14, 25),
(13, 1, 5, 14, 3);

-- Sale 14: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(14, TIMESTAMP(CURDATE() - INTERVAL 85 DAY, '16:30:00'), 'cash', 1, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(14, 1, 5, 2, 5.50, NULL, NULL),   -- Advil 200mg x2
(14, 2, 1, 1, 3.50, NULL, NULL);   -- Panadol 500mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(14, 1, 16, 5, 2),
(14, 2, 11, 1, 1);

-- Sale 17: Nour El Hajj
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(17, TIMESTAMP(CURDATE() - INTERVAL 65 DAY, '09:15:00'), 'cash', 2, 4);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(17, 1, 15, 60, 5.60, 4, 1);   -- Glucophage 850mg x60 (prescription #4 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(17, 1, 25, 15, 60);

-- Sale 18: Georges Khoury
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(18, TIMESTAMP(CURDATE() - INTERVAL 58 DAY, '17:10:00'), 'card', 1, 1);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(18, 1, 9, 28, 9.25, 1, 1);   -- Coumadin 5mg x28 (prescription #1 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(18, 1, 4, 9, 28);

-- Sale 20: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(20, TIMESTAMP(CURDATE() - INTERVAL 50 DAY, '11:30:00'), 'card', 1, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(20, 1, 25, 1, 5.75, NULL, NULL),   -- Panadol Cold & Flu x1
(20, 2, 18, 1, 5.80, NULL, NULL),   -- Claritine 10mg x1
(20, 3, 1, 2, 3.50, NULL, NULL);   -- Panadol 500mg x2
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(20, 1, 33, 25, 1),
(20, 2, 27, 18, 1),
(20, 3, 11, 1, 2);

-- Sale 21: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(21, TIMESTAMP(CURDATE() - INTERVAL 40 DAY, '10:10:00'), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(21, 1, 7, 2, 4.20, NULL, NULL),   -- Aspirin Protect 100mg x2
(21, 2, 2, 1, 4.25, NULL, NULL);   -- Panadol Extra x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(21, 1, 17, 7, 2),
(21, 2, 40, 2, 1);

-- Sale 22: Hassan Moussa
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(22, TIMESTAMP(CURDATE() - INTERVAL 35 DAY, '15:25:00'), 'cash', 2, 9);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(22, 1, 1, 2, 3.50, NULL, NULL),   -- Panadol 500mg x2
(22, 2, 5, 1, 5.50, NULL, NULL);   -- Advil 200mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(22, 1, 11, 1, 2),
(22, 2, 16, 5, 1);

-- Sale 24: Nour El Hajj
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(24, TIMESTAMP(CURDATE() - INTERVAL 25 DAY, '09:35:00'), 'card', 2, 4);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(24, 1, 15, 60, 5.60, 4, 1);   -- Glucophage 850mg x60 (prescription #4 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(24, 1, 25, 15, 60);

-- Sale 25: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(25, TIMESTAMP(CURDATE() - INTERVAL 22 DAY, '16:50:00'), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(25, 1, 3, 2, 2.75, NULL, NULL),   -- Adol 500mg x2
(25, 2, 1, 1, 3.50, NULL, NULL),   -- Panadol 500mg x1
(25, 3, 18, 1, 6.20, NULL, NULL);   -- Claritine 10mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(25, 1, 6, 3, 2),
(25, 2, 11, 1, 1),
(25, 3, 27, 18, 1);

-- Sale 27: Ali Hamdan
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(27, TIMESTAMP(CURDATE() - INTERVAL 15 DAY, '13:30:00'), 'card', 2, 3);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(27, 1, 11, 21, 7.25, 3, 1);   -- Amoxil 500mg x21 (prescription #3 line 1)
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(27, 1, 39, 11, 15),
(27, 1, 21, 11, 6);

-- Sale 29: Maya Saad
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(29, TIMESTAMP(CURDATE() - INTERVAL 8 DAY, '17:20:00'), 'insurance', 2, 2);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(29, 1, 10, 14, 14.50, 2, 1),   -- Augmentin 1g x14 (prescription #2 line 1)
(29, 2, 1, 1, 3.50, NULL, NULL);   -- Panadol 500mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(29, 1, 3, 10, 14),
(29, 2, 1, 1, 1);

-- Sale 30: Georges Khoury
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(30, TIMESTAMP(CURDATE() - INTERVAL 5 DAY, '12:00:00'), 'cash', 1, 1);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(30, 1, 2, 2, 4.25, NULL, NULL),   -- Panadol Extra x2
(30, 2, 18, 1, 6.20, NULL, NULL);   -- Claritine 10mg x1
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(30, 1, 13, 2, 2),
(30, 2, 7, 18, 1);

-- Sale 32: Rita Gemayel
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(32, TIMESTAMP(CURDATE() - INTERVAL 1 DAY, '18:30:00'), 'card', 1, 10);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(32, 1, 1, 2, 3.50, NULL, NULL);   -- Panadol 500mg x2
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(32, 1, 1, 1, 2);

-- Sale 33: walk-in customer
INSERT INTO SALE (sale_id, sale_datetime, payment_method, employee_id, patient_id) VALUES
(33, NOW(), 'cash', 2, NULL);
INSERT INTO SALE_LINE (sale_id, line_no, medicine_id, qty_sold, unit_price, prescription_id, rx_line_no) VALUES
(33, 1, 1, 2, 3.50, NULL, NULL);   -- Panadol 500mg x2
INSERT INTO SALE_LINE_BATCH (sale_id, line_no, batch_id, medicine_id, qty_drawn) VALUES
(33, 1, 1, 1, 2);

-- ---------------------------------------------------------------------
-- Recall: the Ministry flags two lots that were already sold to patients.
-- ---------------------------------------------------------------------
INSERT INTO RECALL (recall_id, reason, severity, recall_date, status, source, employee_id) VALUES
(1, 'Tablets failed dissolution testing (precautionary recall)', 'medium', CURDATE(), 'open',
 'Ministry of Public Health circular', 1);
INSERT INTO RECALL_BATCH (recall_id, batch_id) VALUES
(1, 1),
(1, 13);

-- ---------------------------------------------------------------------
-- Derived data
-- ---------------------------------------------------------------------
-- stock on hand = received - everything drawn by sales (correlated subquery)
UPDATE BATCH b
SET b.qty_on_hand = b.qty_received - (SELECT COALESCE(SUM(slb.qty_drawn), 0)
                                      FROM SALE_LINE_BATCH slb
                                      WHERE slb.batch_id = b.batch_id);

-- recalled batches are quarantined (can no longer be sold)
UPDATE BATCH
SET is_quarantined = TRUE
WHERE batch_id IN (SELECT batch_id FROM RECALL_BATCH);

COMMIT;

-- quick overview printed after loading
SELECT (SELECT COUNT(*) FROM MEDICINE)               AS medicines,
       (SELECT COUNT(*) FROM BATCH)                  AS batches,
       (SELECT COUNT(*) FROM SALE)                   AS sales,
       (SELECT COUNT(*) FROM SALE_LINE)              AS sale_lines,
       (SELECT COUNT(*) FROM SALE_LINE_BATCH)        AS batch_draws,
       (SELECT COUNT(*) FROM PRESCRIPTION_LINE)      AS prescription_lines,
       (SELECT COUNT(*) FROM MEDICINE_PRICE_HISTORY) AS price_rows;
