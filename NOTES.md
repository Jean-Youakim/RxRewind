# RxRewind - design notes

## What changed in version 2

The database was rebuilt to follow the CDM / LDM v2 and to use only the SQL covered
in class (Chapters 4 to 7).

- **19 tables (LDM v2).** New `PRESCRIPTION_LINE`: a prescription is a header (patient,
  doctor, dates, status) with one line per medicine (quantity per fill, refills, dosage).
  A sale line points to a prescription LINE through the composite key
  `(prescription_id, rx_line_no, medicine_id)`, so the medicine sold must be the one prescribed.
- **No price column on MEDICINE.** Every price is a row of `MEDICINE_PRICE_HISTORY`; the
  current price is the view `V_CURRENT_PRICE` (latest `valid_from`). The price is no longer
  stored twice. `SALE_LINE.unit_price` stays: it is the price at the time of the sale.
- **No triggers, no stored procedures.** Their logic moved to `app/rules.py` as plain
  SELECT / INSERT / UPDATE statements run inside one transaction (START TRANSACTION ...
  COMMIT, or ROLLBACK on any error):

  | Before (v1)                    | Now (v2)                                                |
  |--------------------------------|---------------------------------------------------------|
  | `trg_medicine_price_history_*` | `rules.record_price()` inserts the history row          |
  | `trg_batch_bi`                 | `rules.receive_batch()` inserts `qty_on_hand = qty_received` |
  | `trg_recall_batch_ai`          | `rules.create_recall()` runs `UPDATE BATCH SET is_quarantined = TRUE` |
  | `sp_add_sale_line`             | `rules.add_sale_line()`                                 |
  | `sp_receive_batch`             | `rules.receive_batch()`                                 |
  | `sp_create_recall`             | `rules.create_recall()`                                 |

- **Constraints from class do the protecting.** Composite foreign keys enforce the four
  matching rules (batch supplier = order supplier, batch = PO line medicine, draw = batch of the
  sold medicine, dispensed = prescribed medicine); CHECKs keep stock between 0 and the quantity
  received, so two sales can never oversell a batch even without row locks.
- **WITH CHECK OPTION.** The point of sale reads and decrements stock through
  `V_SELLABLE_BATCH` (not expired, not quarantined) WITH CHECK OPTION.
- **GRANT / REVOKE.** `sql/03_users.sql` creates `owner` (all privileges) and `staff`
  (daily work, read-only medicines and prices, read-only employees).
  The app connects with the account that matches the logged-in role.
- **Window functions removed** (time travel page): previous price and running stock are now
  computed in Python from a plain ordered SELECT.
- **Seed is plain INSERTs** with explicit ids (`sql/04_seed.sql`). Stock and quarantine are set
  at the end with two UPDATEs that use subqueries.

## Decisions

- **EMPLOYEE.password_hash** is an implementation column needed for login; it is not part of
  the CDM. Passwords are hashed by werkzeug (pbkdf2), never stored in clear.
- **Foreign-key policy:** ON DELETE CASCADE only for rows that are part of their parent (lines
  of an order / sale / prescription, composition, price history, a recall's batch list); ON
  DELETE NO ACTION everywhere else, because pharmacy records are kept. ON UPDATE CASCADE
  everywhere except on columns that also appear in a CHECK, where MySQL refuses CASCADE
  (error 3823): those FKs use ON UPDATE NO ACTION. Surrogate keys never change, so nothing is
  lost in practice.
- **Deleting a medicine:** possible only while it was never ordered, stocked, prescribed or
  sold (its price history and composition go with it). Otherwise the FK refuses and the app
  shows a friendly message.
- **Prescription fills:** fills allowed = 1 + refills_allowed; each fill (one sale line) gives
  at most qty_prescribed units; the prescription must be active, not expired, and belong to the
  sale's patient. Counted by the view `V_RX_LINE_FILLS`.
- **First-expiry-first-out:** batches are drawn by `ORDER BY expiry_date, batch_id` from
  `V_SELLABLE_BATCH`. The decrement is `UPDATE ... WHERE batch_id = ? AND qty_on_hand >= ?`;
  if another sale took the units meanwhile, no row matches and the sale is rolled back.
- **"As of date D"** means the end of day D, for prices and for batch stock.
- **Seed timeline:** each seed sale draws from the batches that were sellable on the day of that
  sale (so some older sales used lots that have expired since), at the price in force at that
  moment.
- **MySQL has no CREATE DOMAIN / CREATE ASSERTION** (Chapter 6 shows them in standard SQL):
  domains are written as column types plus CHECK constraints instead.
- **MySQL helper functions** used: NOW(), CURDATE(), DATE(), DATEDIFF(), TIMESTAMP(),
  COALESCE() (NULL to 0), CASE, LIMIT and `INTERVAL n DAY` date arithmetic. Lists such as a
  medicine's ingredients or a PO line's lots are joined into one string in Python, not with
  GROUP_CONCAT. `AUTO_INCREMENT` (surrogate key numbering) and `CHARACTER SET utf8mb4`
  (Arabic and accented names) are MySQL extras kept on purpose.
- **INTERSECT / EXCEPT** (queries QF2, QF3) need MySQL 8.0.31+. The Chapter 5 slides say
  MySQL lacks them; the course-style equivalents are IN / NOT IN subqueries (QD3).

## Model version

The authoritative model is the finalized **CDM v2 / LDM v2** (`RxRewind_CDM_LDM.pdf`).
`EMPLOYEE.password_hash` is an implementation column needed for login and is not drawn in the
LDM. The prescription rule implemented (at most `qty_prescribed` per fill, at most
`refills_allowed + 1` fills) is stricter than the LDM's total rule and therefore satisfies it.

## Rules enforced by the application (general constraints)

These are the LDM's rules that a FOREIGN KEY or CHECK cannot express. In standard SQL they would
be general constraints (Chapter 6, CHECK (NOT EXISTS ...)); MySQL cannot enforce those, so
`app/rules.py` checks them inside the same transaction as the change (ROLLBACK on failure).

```sql
-- R1. a prescription-only medicine is sold against a prescription line of the sale's patient
CHECK (NOT EXISTS (SELECT * FROM SALE_LINE sl, MEDICINE m, SALE s
                   WHERE m.medicine_id = sl.medicine_id AND s.sale_id = sl.sale_id
                     AND m.requires_prescription = TRUE
                     AND (sl.prescription_id IS NULL
                          OR s.patient_id <> (SELECT p.patient_id FROM PRESCRIPTION p
                                              WHERE p.prescription_id = sl.prescription_id))))

-- R2. a prescription line is filled at most refills_allowed + 1 times
CHECK (NOT EXISTS (SELECT * FROM PRESCRIPTION_LINE pl
                   WHERE pl.refills_allowed + 1 <
                         (SELECT COUNT(*) FROM SALE_LINE sl
                          WHERE sl.prescription_id = pl.prescription_id
                            AND sl.rx_line_no = pl.line_no)))

-- R3. the units drawn from batches add up to the quantity sold
CHECK (NOT EXISTS (SELECT * FROM SALE_LINE sl
                   WHERE sl.qty_sold <> (SELECT SUM(slb.qty_drawn) FROM SALE_LINE_BATCH slb
                                         WHERE slb.sale_id = sl.sale_id
                                           AND slb.line_no = sl.line_no)))

-- R4. stock on hand = received - drawn
CHECK (NOT EXISTS (SELECT * FROM BATCH b
                   WHERE b.qty_on_hand <> b.qty_received -
                         (SELECT COALESCE(SUM(slb.qty_drawn), 0) FROM SALE_LINE_BATCH slb
                          WHERE slb.batch_id = b.batch_id)))
```

Also checked at the time of the sale (they depend on the date, so they are not static
constraints): the prescription is active and not expired, each fill gives at most
`qty_prescribed` units, and units are drawn only from non-expired, non-quarantined batches
(view `V_SELLABLE_BATCH`). The current price is the view `V_CURRENT_PRICE`.

## Simultaneous checkouts and deliveries (locking reads)

Two transactions that overlap could each read the same "what is left" before either one
commits. Three places are protected:

- **Stock** cannot be oversold: `UPDATE ... SET qty_on_hand = qty_on_hand - ? WHERE
  qty_on_hand >= ?` locks the batch row and re-checks the quantity (plus the CHECK on
  `qty_on_hand`).
- **The last fill of a prescription** (rule R2): `add_sale_line` first locks the PRESCRIPTION
  row with `SELECT ... FOR UPDATE`, so a second checkout using the same prescription waits
  until the first one commits; it then counts the fills with `SELECT ... FOR SHARE`, a
  locking read that sees the fill just committed (a plain SELECT would read the older
  snapshot of its transaction under REPEATABLE READ).
- **The units left to receive on a purchase-order line**: `receive_batch` locks the
  PURCHASE_ORDER row with `FOR UPDATE` and sums the delivered quantities with `FOR SHARE`.

The PRESCRIPTION row (not PRESCRIPTION_LINE) is locked because `FOR UPDATE` needs the UPDATE
privilege, which the staff account has on PRESCRIPTION only (`sql/03_users.sql`).

## Known limitations

- **No CSRF tokens on forms** (local-only course demo).
- **Demo passwords** in `sql/03_users.sql` and `.env.example` must be changed for real use.
