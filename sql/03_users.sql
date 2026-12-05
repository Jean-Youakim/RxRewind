-- =====================================================================
-- RxRewind - 03_users.sql                             (COE 418, Chapter 6)
-- Access control with GRANT / REVOKE (discretionary access control).
--
-- Two database accounts mirror the two roles of the application:
--   owner : everything on the rxrewind database
--   staff : daily work only. The DATABASE itself (not just the app)
--              stops staff from changing prices, adding or deleting
--              medicines, or managing employees.
-- The app connects as owner when the owner is logged in and as staff
-- when a staff member is logged in (see .env: DB_OWNER_USER / DB_STAFF_USER).
-- The login page itself runs on the main application account (DB_USER),
-- so staff never needs to read EMPLOYEE.password_hash.
--
-- Run this file as a MySQL ADMIN (e.g. root), AFTER 01_schema.sql and
-- 02_views.sql, because only an admin may create users.
-- The passwords below must be the same as DB_OWNER_PASSWORD and
-- DB_STAFF_PASSWORD in .env.
-- =====================================================================

DROP USER IF EXISTS 'owner'@'localhost';
DROP USER IF EXISTS 'staff'@'localhost';
DROP USER IF EXISTS 'rx_auditor'@'localhost';

CREATE USER 'owner'@'localhost' IDENTIFIED BY 'owner123';
CREATE USER 'staff'@'localhost' IDENTIFIED BY 'staff123';

-- ---------------------------------------------------------------------
-- OWNER: all privileges on every table and view of the database,
-- and may pass them on to other users (WITH GRANT OPTION).
-- ---------------------------------------------------------------------
GRANT ALL PRIVILEGES ON rxrewind.* TO 'owner'@'localhost' WITH GRANT OPTION;

-- ---------------------------------------------------------------------
-- STAFF: may read every table and view (needed to sell and look things up)
-- EXCEPT the password hashes: on EMPLOYEE only the listed columns are
-- readable (same column-list syntax as UPDATE (columnList), Ch. 6).
-- ---------------------------------------------------------------------
GRANT SELECT ON rxrewind.SUPPLIER                    TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.MEDICINE                    TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.MEDICINE_PRICE_HISTORY      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.INGREDIENT                  TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.MEDICINE_INGREDIENT         TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.INGREDIENT_INTERACTION      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.PURCHASE_ORDER              TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.PO_LINE                     TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.BATCH                       TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.RECALL                      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.RECALL_BATCH                TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.PATIENT                     TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.DOCTOR                      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.PRESCRIPTION                TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.PRESCRIPTION_LINE           TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.SALE                        TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.SALE_LINE                   TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.SALE_LINE_BATCH             TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_CURRENT_PRICE             TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_SELLABLE_BATCH            TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_STOCK_BY_MEDICINE         TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_EXPIRING_SOON             TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_MEDICINE_INTERACTION      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_DUPLICATE_INGREDIENT      TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_RX_LINE_FILLS             TO 'staff'@'localhost';
GRANT SELECT ON rxrewind.V_RECALL_TRACE              TO 'staff'@'localhost';
GRANT SELECT (employee_id, full_name, username, role, hire_date, is_active)
      ON rxrewind.EMPLOYEE TO 'staff'@'localhost';

-- ... and write only what the daily work needs:
-- point of sale: stock is decremented ONLY through the sellable-batch view,
-- whose WITH CHECK OPTION refuses rows that are expired or quarantined
GRANT INSERT ON rxrewind.SALE                        TO 'staff'@'localhost';
GRANT INSERT ON rxrewind.SALE_LINE                   TO 'staff'@'localhost';
GRANT INSERT ON rxrewind.SALE_LINE_BATCH             TO 'staff'@'localhost';
GRANT UPDATE ON rxrewind.V_SELLABLE_BATCH            TO 'staff'@'localhost';

-- receiving stock (INSERT) and recalls: on BATCH itself staff may only change
-- the quarantine flag, never qty_on_hand (UPDATE (columnList), Ch. 6 p68)
GRANT INSERT ON rxrewind.BATCH                       TO 'staff'@'localhost';
GRANT UPDATE (is_quarantined) ON rxrewind.BATCH      TO 'staff'@'localhost';

-- purchase orders and recalls
GRANT INSERT, UPDATE ON rxrewind.PURCHASE_ORDER      TO 'staff'@'localhost';
GRANT INSERT ON rxrewind.PO_LINE                     TO 'staff'@'localhost';
GRANT INSERT, UPDATE ON rxrewind.RECALL              TO 'staff'@'localhost';
GRANT INSERT ON rxrewind.RECALL_BATCH                TO 'staff'@'localhost';

-- prescriptions
GRANT INSERT, UPDATE ON rxrewind.PRESCRIPTION        TO 'staff'@'localhost';
GRANT INSERT ON rxrewind.PRESCRIPTION_LINE           TO 'staff'@'localhost';

-- people and reference data
GRANT INSERT, UPDATE, DELETE ON rxrewind.PATIENT     TO 'staff'@'localhost';
GRANT INSERT, UPDATE, DELETE ON rxrewind.DOCTOR      TO 'staff'@'localhost';
GRANT INSERT, UPDATE, DELETE ON rxrewind.SUPPLIER    TO 'staff'@'localhost';
GRANT INSERT, DELETE ON rxrewind.INGREDIENT          TO 'staff'@'localhost';
GRANT INSERT, DELETE ON rxrewind.INGREDIENT_INTERACTION TO 'staff'@'localhost';

-- medicines: staff may edit the details and the composition, but NOT the price
-- (only SELECT on MEDICINE_PRICE_HISTORY) and may not add or delete
-- a medicine (no INSERT / DELETE on MEDICINE).
GRANT UPDATE ON rxrewind.MEDICINE                    TO 'staff'@'localhost';
GRANT INSERT, DELETE ON rxrewind.MEDICINE_INGREDIENT TO 'staff'@'localhost';

-- Nothing is granted to staff on EMPLOYEE beyond reading the columns above:
-- employees are managed by the owner only.

-- ---------------------------------------------------------------------
-- REVOKE example: an external auditor gets temporary read access to the
-- recall trace (e.g. during a Ministry inspection), which is then removed.
-- ---------------------------------------------------------------------
CREATE USER 'rx_auditor'@'localhost' IDENTIFIED BY 'auditor_db_password';
GRANT SELECT ON rxrewind.V_RECALL_TRACE TO 'rx_auditor'@'localhost';
SHOW GRANTS FOR 'rx_auditor'@'localhost';

REVOKE SELECT ON rxrewind.V_RECALL_TRACE FROM 'rx_auditor'@'localhost';
SHOW GRANTS FOR 'rx_auditor'@'localhost';      -- only USAGE (= no privileges) is left
DROP USER 'rx_auditor'@'localhost';

-- what each role ended up with
SHOW GRANTS FOR 'owner'@'localhost';
SHOW GRANTS FOR 'staff'@'localhost';
