-- =====================================================================
-- RxRewind - 01_schema.sql                          (COE 418, Chapter 6)
-- Creates the 19 tables of the logical data model (LDM v2).
--
-- Only SQL-DDL features covered in class are used:
--   data types ....... INT, VARCHAR, DECIMAL, BOOLEAN, DATE, DATETIME
--   NOT NULL ......... data occurrence constraint
--   CHECK ............ domain / general constraints
--   PRIMARY KEY ...... key uniqueness + entity integrity
--   UNIQUE ........... alternate keys (and targets of composite FKs)
--   FOREIGN KEY ...... referential integrity, with ON DELETE / ON UPDATE
--   DEFAULT .......... default column values
-- MySQL extra: AUTO_INCREMENT numbers new surrogate keys 1, 2, 3, ...
--
-- Naming: tables in CAPITALS, columns in lower case (course convention),
--         every constraint is named so error messages say which rule failed.
--
-- Foreign-key policy (same everywhere):
--   ON DELETE CASCADE   only for rows that are PART of their parent
--                       (lines of an order / sale / prescription, ...)
--   ON DELETE NO ACTION for everything else: pharmacy records are kept,
--                       so a referenced row cannot be deleted
--   ON UPDATE CASCADE   everywhere, EXCEPT on columns that also appear in a
--                       CHECK: MySQL refuses CASCADE there (error 3823), so
--                       those few FKs use ON UPDATE NO ACTION.
--
-- Running this file DROPS and recreates the database (also used to reset it).
-- Requires MySQL 8.0.16+ (CHECK constraints are enforced from 8.0.16).
-- =====================================================================

DROP DATABASE IF EXISTS rxrewind;
CREATE DATABASE rxrewind CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE rxrewind;

-- =====================================================================
-- 1. STAFF
-- =====================================================================

-- EMPLOYEE: people who log in to the system.
-- password_hash stores the hashed login password (never the password itself).
CREATE TABLE EMPLOYEE (
    employee_id   INT           NOT NULL AUTO_INCREMENT,
    full_name     VARCHAR(100)  NOT NULL,
    username      VARCHAR(50)   NOT NULL,
    password_hash VARCHAR(255)  NOT NULL,
    role          VARCHAR(10)   NOT NULL,
    hire_date     DATE,
    is_active     BOOLEAN       NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_employee PRIMARY KEY (employee_id),
    CONSTRAINT uq_employee_username UNIQUE (username),             -- one login per employee
    CONSTRAINT chk_employee_role CHECK (role IN ('owner', 'staff'))
);

-- =====================================================================
-- 2. SUPPLIERS & STOCK
-- =====================================================================

-- SUPPLIER: companies the pharmacy buys from.
CREATE TABLE SUPPLIER (
    supplier_id INT           NOT NULL AUTO_INCREMENT,
    name        VARCHAR(100)  NOT NULL,
    phone       VARCHAR(30),
    address     VARCHAR(200),
    CONSTRAINT pk_supplier PRIMARY KEY (supplier_id)
);

-- MEDICINE: a sellable product (brand + form + strength).
-- No price column: the current price is the latest MEDICINE_PRICE_HISTORY row
-- (see view V_CURRENT_PRICE), so the price is never stored twice.
CREATE TABLE MEDICINE (
    medicine_id           INT           NOT NULL AUTO_INCREMENT,
    barcode               VARCHAR(20)   NOT NULL,
    name                  VARCHAR(100)  NOT NULL,
    brand                 VARCHAR(100),
    dosage_form           VARCHAR(30),
    strength              VARCHAR(30),
    category              VARCHAR(50),
    requires_prescription BOOLEAN       NOT NULL DEFAULT FALSE,
    reorder_level         INT           NOT NULL DEFAULT 0,
    CONSTRAINT pk_medicine PRIMARY KEY (medicine_id),
    CONSTRAINT uq_medicine_barcode UNIQUE (barcode),               -- a scan finds one product
    CONSTRAINT chk_medicine_reorder_level CHECK (reorder_level >= 0)
);

-- PURCHASE_ORDER: an order sent to one supplier by one employee.
CREATE TABLE PURCHASE_ORDER (
    po_id         INT          NOT NULL AUTO_INCREMENT,
    order_date    DATE         NOT NULL,
    expected_date DATE,
    status        VARCHAR(20)  NOT NULL DEFAULT 'draft',
    supplier_id   INT          NOT NULL,
    employee_id   INT          NOT NULL,
    CONSTRAINT pk_purchase_order PRIMARY KEY (po_id),
    -- target of BATCH's composite FK (po_id, supplier_id)
    CONSTRAINT uq_po_supplier UNIQUE (po_id, supplier_id),
    CONSTRAINT chk_po_status CHECK (status IN ('draft', 'sent', 'received', 'cancelled')),
    CONSTRAINT chk_po_dates CHECK (expected_date IS NULL OR expected_date >= order_date),
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES SUPPLIER (supplier_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT fk_po_employee FOREIGN KEY (employee_id) REFERENCES EMPLOYEE (employee_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- PO_LINE: one medicine on a purchase order.
-- line_no is a relative identifier: PK = (po_id, line_no).
CREATE TABLE PO_LINE (
    po_id       INT            NOT NULL,
    line_no     INT            NOT NULL,
    medicine_id INT            NOT NULL,
    qty_ordered INT            NOT NULL,
    unit_cost   DECIMAL(10,2)  NOT NULL,
    CONSTRAINT pk_po_line PRIMARY KEY (po_id, line_no),
    -- target of BATCH's composite FK (po_id, po_line_no, medicine_id)
    CONSTRAINT uq_po_line_medicine UNIQUE (po_id, line_no, medicine_id),
    CONSTRAINT chk_po_line_qty CHECK (qty_ordered > 0),
    CONSTRAINT chk_po_line_cost CHECK (unit_cost >= 0),
    CONSTRAINT fk_po_line_po FOREIGN KEY (po_id) REFERENCES PURCHASE_ORDER (po_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- lines are part of the PO
    CONSTRAINT fk_po_line_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- BATCH: one physical lot of one medicine on the shelves.
-- qty_on_hand is DERIVED (qty_received - units drawn by sales); the application
-- keeps it up to date in the same transaction as each sale.
-- po_id / po_line_no are NULL for stock received without a purchase order.
CREATE TABLE BATCH (
    batch_id       INT            NOT NULL AUTO_INCREMENT,
    lot_number     VARCHAR(30)    NOT NULL,
    received_date  DATE           NOT NULL,
    expiry_date    DATE           NOT NULL,
    qty_received   INT            NOT NULL,
    qty_on_hand    INT            NOT NULL,
    unit_cost      DECIMAL(10,2)  NOT NULL,
    is_quarantined BOOLEAN        NOT NULL DEFAULT FALSE,
    medicine_id    INT            NOT NULL,
    supplier_id    INT            NOT NULL,
    po_id          INT            NULL,
    po_line_no     INT            NULL,
    CONSTRAINT pk_batch PRIMARY KEY (batch_id),
    -- target of SALE_LINE_BATCH's composite FK (batch_id, medicine_id)
    CONSTRAINT uq_batch_medicine UNIQUE (batch_id, medicine_id),
    CONSTRAINT chk_batch_qty_received CHECK (qty_received > 0),
    -- stock never goes negative and never exceeds what was delivered
    CONSTRAINT chk_batch_qty_on_hand CHECK (qty_on_hand BETWEEN 0 AND qty_received),
    CONSTRAINT chk_batch_unit_cost CHECK (unit_cost >= 0),
    CONSTRAINT chk_batch_dates CHECK (expiry_date > received_date),
    -- the PO link is all-or-nothing: both columns NULL or both filled
    CONSTRAINT chk_batch_po_link CHECK ((po_id IS NULL) = (po_line_no IS NULL)),
    CONSTRAINT fk_batch_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT fk_batch_supplier FOREIGN KEY (supplier_id) REFERENCES SUPPLIER (supplier_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    -- RULE: a batch fulfilling a PO line is the medicine ordered on that line
    CONSTRAINT fk_batch_po_line FOREIGN KEY (po_id, po_line_no, medicine_id)
        REFERENCES PO_LINE (po_id, line_no, medicine_id)
        ON DELETE NO ACTION ON UPDATE NO ACTION,
    -- RULE: a batch from a PO comes from that PO's supplier
    CONSTRAINT fk_batch_po_supplier FOREIGN KEY (po_id, supplier_id)
        REFERENCES PURCHASE_ORDER (po_id, supplier_id)
        ON DELETE NO ACTION ON UPDATE NO ACTION
);

-- =====================================================================
-- 3. MEDICINE CATALOG & PRICING
-- =====================================================================

-- MEDICINE_PRICE_HISTORY: every price a medicine has had.
-- Price in force at time T = the row with the latest valid_from <= T.
CREATE TABLE MEDICINE_PRICE_HISTORY (
    history_id  INT            NOT NULL AUTO_INCREMENT,
    medicine_id INT            NOT NULL,
    unit_price  DECIMAL(10,2)  NOT NULL,
    valid_from  DATETIME       NOT NULL,
    changed_by  INT            NOT NULL,
    CONSTRAINT pk_price_history PRIMARY KEY (history_id),
    -- a medicine cannot have two prices starting at the same moment
    CONSTRAINT uq_price_history_medicine_from UNIQUE (medicine_id, valid_from),
    CONSTRAINT chk_price_history_unit_price CHECK (unit_price >= 0),
    CONSTRAINT fk_price_history_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- history is part of the medicine
    CONSTRAINT fk_price_history_employee FOREIGN KEY (changed_by) REFERENCES EMPLOYEE (employee_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- INGREDIENT: an active substance (paracetamol, ibuprofen, ...).
CREATE TABLE INGREDIENT (
    ingredient_id INT           NOT NULL AUTO_INCREMENT,
    name          VARCHAR(100)  NOT NULL,
    CONSTRAINT pk_ingredient PRIMARY KEY (ingredient_id),
    CONSTRAINT uq_ingredient_name UNIQUE (name)
);

-- MEDICINE_INGREDIENT: composition of each medicine (M:N "Formulated_with").
CREATE TABLE MEDICINE_INGREDIENT (
    medicine_id   INT            NOT NULL,
    ingredient_id INT            NOT NULL,
    amount_mg     DECIMAL(10,2),
    CONSTRAINT pk_medicine_ingredient PRIMARY KEY (medicine_id, ingredient_id),
    CONSTRAINT chk_medicine_ingredient_amount CHECK (amount_mg > 0),
    CONSTRAINT fk_mi_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- composition is part of the medicine
    CONSTRAINT fk_mi_ingredient FOREIGN KEY (ingredient_id) REFERENCES INGREDIENT (ingredient_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- INGREDIENT_INTERACTION: known interaction between two substances
-- (reflexive M:N "Interacts_with"). Each pair is stored once, with a < b.
CREATE TABLE INGREDIENT_INTERACTION (
    ingredient_a_id INT           NOT NULL,
    ingredient_b_id INT           NOT NULL,
    severity        VARCHAR(20)   NOT NULL,
    description     VARCHAR(255),
    CONSTRAINT pk_ingredient_interaction PRIMARY KEY (ingredient_a_id, ingredient_b_id),
    CONSTRAINT chk_interaction_severity CHECK (severity IN ('minor', 'moderate', 'major')),
    -- one row per pair, and no ingredient interacting with itself
    CONSTRAINT chk_interaction_order CHECK (ingredient_a_id < ingredient_b_id),
    CONSTRAINT fk_interaction_a FOREIGN KEY (ingredient_a_id) REFERENCES INGREDIENT (ingredient_id)
        ON DELETE NO ACTION ON UPDATE NO ACTION,
    CONSTRAINT fk_interaction_b FOREIGN KEY (ingredient_b_id) REFERENCES INGREDIENT (ingredient_id)
        ON DELETE NO ACTION ON UPDATE NO ACTION
);

-- =====================================================================
-- 4. RECALLS
-- =====================================================================

-- RECALL: a manufacturer / Ministry recall of one or more batches.
CREATE TABLE RECALL (
    recall_id   INT           NOT NULL AUTO_INCREMENT,
    reason      VARCHAR(255)  NOT NULL,
    severity    VARCHAR(20)   NOT NULL,
    recall_date DATE          NOT NULL,
    status      VARCHAR(20)   NOT NULL DEFAULT 'open',
    source      VARCHAR(100),
    employee_id INT           NOT NULL,
    CONSTRAINT pk_recall PRIMARY KEY (recall_id),
    CONSTRAINT chk_recall_severity CHECK (severity IN ('low', 'medium', 'high')),
    CONSTRAINT chk_recall_status CHECK (status IN ('open', 'resolved')),
    CONSTRAINT fk_recall_employee FOREIGN KEY (employee_id) REFERENCES EMPLOYEE (employee_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- RECALL_BATCH: which batches a recall covers (M:N "Covers_batch").
CREATE TABLE RECALL_BATCH (
    recall_id INT NOT NULL,
    batch_id  INT NOT NULL,
    CONSTRAINT pk_recall_batch PRIMARY KEY (recall_id, batch_id),
    CONSTRAINT fk_rb_recall FOREIGN KEY (recall_id) REFERENCES RECALL (recall_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- the list is part of the recall
    CONSTRAINT fk_rb_batch FOREIGN KEY (batch_id) REFERENCES BATCH (batch_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- =====================================================================
-- 5. SALES & PRESCRIPTIONS
-- =====================================================================

CREATE TABLE PATIENT (
    patient_id INT           NOT NULL AUTO_INCREMENT,
    full_name  VARCHAR(100)  NOT NULL,
    phone      VARCHAR(30),
    CONSTRAINT pk_patient PRIMARY KEY (patient_id)
);

CREATE TABLE DOCTOR (
    doctor_id INT           NOT NULL AUTO_INCREMENT,
    full_name VARCHAR(100)  NOT NULL,
    phone     VARCHAR(30),
    CONSTRAINT pk_doctor PRIMARY KEY (doctor_id)
);

-- PRESCRIPTION: the header written by one doctor for one patient.
CREATE TABLE PRESCRIPTION (
    prescription_id INT          NOT NULL AUTO_INCREMENT,
    issue_date      DATE         NOT NULL,
    expiry_date     DATE         NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'active',
    patient_id      INT          NOT NULL,
    doctor_id       INT          NOT NULL,
    CONSTRAINT pk_prescription PRIMARY KEY (prescription_id),
    CONSTRAINT chk_prescription_status CHECK (status IN ('active', 'cancelled')),
    CONSTRAINT chk_prescription_dates CHECK (expiry_date >= issue_date),
    CONSTRAINT fk_prescription_patient FOREIGN KEY (patient_id) REFERENCES PATIENT (patient_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT fk_prescription_doctor FOREIGN KEY (doctor_id) REFERENCES DOCTOR (doctor_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- PRESCRIPTION_LINE: one prescribed medicine (relative identifier line_no).
-- A fill = one sale line dispensed against this line.
-- Fills allowed = 1 + refills_allowed; each fill gives at most qty_prescribed units.
CREATE TABLE PRESCRIPTION_LINE (
    prescription_id     INT           NOT NULL,
    line_no             INT           NOT NULL,
    medicine_id         INT           NOT NULL,
    qty_prescribed      INT           NOT NULL,
    dosage_instructions VARCHAR(255),
    refills_allowed     INT           NOT NULL DEFAULT 0,
    CONSTRAINT pk_prescription_line PRIMARY KEY (prescription_id, line_no),
    -- target of SALE_LINE's composite FK (prescription_id, rx_line_no, medicine_id)
    CONSTRAINT uq_rx_line_medicine UNIQUE (prescription_id, line_no, medicine_id),
    CONSTRAINT chk_rx_line_qty CHECK (qty_prescribed > 0),
    CONSTRAINT chk_rx_line_refills CHECK (refills_allowed >= 0),
    CONSTRAINT fk_rx_line_prescription FOREIGN KEY (prescription_id)
        REFERENCES PRESCRIPTION (prescription_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- lines are part of the prescription
    CONSTRAINT fk_rx_line_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- SALE: one checkout at the counter. patient_id is NULL for anonymous sales.
CREATE TABLE SALE (
    sale_id        INT          NOT NULL AUTO_INCREMENT,
    sale_datetime  DATETIME     NOT NULL,
    payment_method VARCHAR(20)  NOT NULL,
    employee_id    INT          NOT NULL,
    patient_id     INT          NULL,
    CONSTRAINT pk_sale PRIMARY KEY (sale_id),
    CONSTRAINT chk_sale_payment CHECK (payment_method IN ('cash', 'card', 'insurance')),
    CONSTRAINT fk_sale_employee FOREIGN KEY (employee_id) REFERENCES EMPLOYEE (employee_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    CONSTRAINT fk_sale_patient FOREIGN KEY (patient_id) REFERENCES PATIENT (patient_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);

-- SALE_LINE: one medicine in a sale (relative identifier line_no).
-- unit_price is the price AT THE TIME OF SALE (a snapshot, never recomputed).
-- prescription_id / rx_line_no are NULL unless the line was dispensed on a prescription.
CREATE TABLE SALE_LINE (
    sale_id         INT            NOT NULL,
    line_no         INT            NOT NULL,
    medicine_id     INT            NOT NULL,
    qty_sold        INT            NOT NULL,
    unit_price      DECIMAL(10,2)  NOT NULL,
    prescription_id INT            NULL,
    rx_line_no      INT            NULL,
    CONSTRAINT pk_sale_line PRIMARY KEY (sale_id, line_no),
    -- target of SALE_LINE_BATCH's composite FK (sale_id, line_no, medicine_id)
    CONSTRAINT uq_sale_line_medicine UNIQUE (sale_id, line_no, medicine_id),
    CONSTRAINT chk_sale_line_qty CHECK (qty_sold > 0),
    CONSTRAINT chk_sale_line_price CHECK (unit_price >= 0),
    -- the prescription link is all-or-nothing
    CONSTRAINT chk_sale_line_rx_link CHECK ((prescription_id IS NULL) = (rx_line_no IS NULL)),
    CONSTRAINT fk_sale_line_sale FOREIGN KEY (sale_id) REFERENCES SALE (sale_id)
        ON DELETE CASCADE ON UPDATE CASCADE,                       -- lines are part of the sale
    CONSTRAINT fk_sale_line_medicine FOREIGN KEY (medicine_id) REFERENCES MEDICINE (medicine_id)
        ON DELETE NO ACTION ON UPDATE CASCADE,
    -- RULE: you can only dispense the medicine written on that prescription line
    CONSTRAINT fk_sale_line_rx_line FOREIGN KEY (prescription_id, rx_line_no, medicine_id)
        REFERENCES PRESCRIPTION_LINE (prescription_id, line_no, medicine_id)
        ON DELETE NO ACTION ON UPDATE NO ACTION
);

-- SALE_LINE_BATCH: which batch(es) each sale line was drawn from
-- (M:N "Draws_from"). This is what makes recall tracing possible.
CREATE TABLE SALE_LINE_BATCH (
    sale_id     INT NOT NULL,
    line_no     INT NOT NULL,
    batch_id    INT NOT NULL,
    medicine_id INT NOT NULL,
    qty_drawn   INT NOT NULL,
    CONSTRAINT pk_sale_line_batch PRIMARY KEY (sale_id, line_no, batch_id),
    CONSTRAINT chk_slb_qty CHECK (qty_drawn > 0),
    -- RULE: the draw belongs to a sale line of the SAME medicine ...
    CONSTRAINT fk_slb_sale_line FOREIGN KEY (sale_id, line_no, medicine_id)
        REFERENCES SALE_LINE (sale_id, line_no, medicine_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    -- ... and comes from a batch of that SAME medicine
    CONSTRAINT fk_slb_batch FOREIGN KEY (batch_id, medicine_id)
        REFERENCES BATCH (batch_id, medicine_id)
        ON DELETE NO ACTION ON UPDATE CASCADE
);
