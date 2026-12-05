# RxRewind

Pharmacy management system with **batch tracing** (which lot went to which patient)
and **time travel** (what was the price, or the stock of a batch, on date X).
COE 418 Database Systems project, LAU.

- MySQL 8.0.31+ (CHECK constraints, views, INTERSECT / EXCEPT)
- Python 3.11+ with Flask, PyMySQL (raw parameterized SQL, no ORM) and Bootstrap 5

The database follows the CDM / LDM v2 (15 entities, 19 tables) and uses only the
SQL covered in class (Chapters 4 to 7): tables, keys, CHECK / UNIQUE / FOREIGN KEY
constraints, views (one WITH CHECK OPTION), GRANT / REVOKE, SELECT / INSERT /
UPDATE / DELETE and transactions. There are no triggers or stored procedures: the
business rules (first-expiry-first-out selling, prescription limits, receiving
stock, recalls, price history) are plain SQL statements run by the application
inside one transaction each (`app/rules.py`).

## Demo logins

| Username | Password   | Role                                                                 |
|----------|------------|----------------------------------------------------------------------|
| `owner`  | `owner123` | owner: everything, including prices and employees                    |
| `staff`  | `staff123` | staff: daily work; cannot change medicines, prices or employees      |

## Setup

### 1. Create the database user (once, as a MySQL admin)

```sql
CREATE USER 'rxrewind'@'localhost' IDENTIFIED BY 'choose_a_password';
GRANT ALL PRIVILEGES ON rxrewind.* TO 'rxrewind'@'localhost';
```

### 2. Build the database (run the SQL files in order)

`01_schema.sql` drops and recreates the `rxrewind` database, so this is also how you reset it.

From PowerShell in the project folder:

```powershell
cmd /c "mysql -u rxrewind -p < sql\01_schema.sql"
cmd /c "mysql -u rxrewind -p < sql\02_views.sql"
cmd /c "mysql -u root -p < sql\03_users.sql"
cmd /c "mysql -u rxrewind -p < sql\04_seed.sql"
```

or inside the `mysql` client: `source sql/01_schema.sql;` and so on.

`03_users.sql` creates the two role accounts `owner` and `staff` with GRANT, so it
must be run by an admin (root). The passwords in the file must be the same as `DB_OWNER_PASSWORD` and
`DB_STAFF_PASSWORD` in `.env`. It only has
to be run once: the privileges stay in place when the database is rebuilt.

### 3. Create `.env`

Copy `.env.example` to `.env` and fill in the values:

```
DB_HOST=127.0.0.1
DB_USER=rxrewind
DB_PASSWORD=choose_a_password
DB_NAME=rxrewind
DB_OWNER_USER=owner
DB_OWNER_PASSWORD=the_owner_password_from_03_users.sql
DB_STAFF_USER=staff
DB_STAFF_PASSWORD=the_staff_password_from_03_users.sql
FLASK_SECRET_KEY=some_long_random_string
```

The app connects as `owner` while the owner is logged in and as `staff` while a staff
member is logged in, so the database itself refuses what staff may not do (for example
changing a price, or changing stock other than through a sale). The login page runs on
`DB_USER`, so `staff` cannot read the password hashes. If you leave the four
`DB_OWNER_*` / `DB_STAFF_*` lines out, the app simply uses `DB_USER` for everything.

### 4. Install the Python packages

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Shortcut to rebuild the database later with the credentials from `.env`
(runs 01, 02 and 04):

```powershell
.venv\Scripts\python scripts\run_sql.py
```

### 5. Run

```powershell
.venv\Scripts\flask run
```

Open <http://127.0.0.1:5000> and log in. The app listens on 127.0.0.1 only, debug off.

## The queries for the report

`sql/05_queries.sql` has one labeled query per topic of Chapter 5 (simple queries,
sorting, aggregation, nested queries, joins, UNION / INTERSECT / EXCEPT, INSERT / UPDATE /
DELETE, transactions), plus the views, time travel, recall trace, and the constraints
rejecting bad data. Each query shows its relational algebra (Chapter 4) where it helps.
Some statements are meant to fail, so run it with `--force`:

```powershell
cmd /c "mysql -u rxrewind -p --force --table < sql\05_queries.sql"
```

or `.venv\Scripts\python scripts\run_sql.py sql/05_queries.sql --force`.
All data-changing examples are rolled back.

## Project layout

```
sql/01_schema.sql        19 tables: keys, CHECK, UNIQUE and FOREIGN KEY constraints
sql/02_views.sql         8 views: current price, sellable batches (WITH CHECK OPTION), stock,
                         expiring soon, interactions, duplicate ingredients, prescription fills,
                         recall trace
sql/03_users.sql         GRANT / REVOKE: owner and staff database accounts
sql/04_seed.sql          sample data, plain INSERTs (dates relative to today)
sql/05_queries.sql       labeled queries for the report and the presentation
app/rules.py             business rules as plain SQL in one transaction: sale (FEFO +
                         prescription rules), receiving stock, recalls, price changes
app/db.py                connection per request (owner / staff account), query helpers,
                         transactions, friendly error messages
app/stock_defaults.py    suggested cost, lot number, expiry and quantity for orders and deliveries
app/auth.py              login/logout, owner-only decorator
app/routes/              one module per area (sales, batches, recalls, ...)
scripts/run_sql.py       runs the SQL files with the .env credentials
scripts/smoke_test.py    clicks through every page as owner and staff (writes test data)
scripts/edge_cases_test.py  wrong, missing and extreme input on every form (writes test data)
NOTES.md                 design decisions
```

## Things to try in the demo

1. **New sale**: scan `5281001000097` (Coumadin, prescription-only), add `Advil`, pick patient
   *Georges Khoury*. The page warns about a major warfarin interaction, then lets you pick his
   prescription line. The receipt shows which lot every unit came from (first-expiry-first-out).
2. **Prescriptions**: prescription #1 has two lines (Coumadin and Lipitor), each with its own
   fills left.
3. **Recalls > Trace** on recall #1: the patients to call, with phone numbers.
4. **Time travel**: Panadol 500mg on a date 150 days ago shows $3.00 (today $3.50).
5. **Show SQL** at the bottom of every page shows the exact statements that ran.
