"""Medicines: list/search, add, edit, delete and the ingredient composition editor.

Only the owner can add or delete medicines or change a price. MEDICINE has no
price column: a price is a row of MEDICINE_PRICE_HISTORY (rules.record_price),
and the current price comes from the view V_CURRENT_PRICE.
"""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from ..auth import is_owner, login_required, owner_required
from .. import rules
from ..db import RuleError, execute, friendly_error, query, query_one, run, transaction
from ..utils import checkbox, decimal, integer, like, text

bp = Blueprint("medicines", __name__, url_prefix="/medicines")


def read_medicine_form(form):
    return {
        "barcode": text(form, "barcode"),
        "name": text(form, "name"),
        "brand": text(form, "brand"),
        "dosage_form": text(form, "dosage_form"),
        "strength": text(form, "strength"),
        "category": text(form, "category"),
        "unit_price": decimal(form, "unit_price"),
        "requires_prescription": checkbox(form, "requires_prescription"),
        "reorder_level": integer(form, "reorder_level") or 0,
    }


@bp.route("")
@login_required
def index():
    q = request.args.get("q", "").strip()
    sql = (
        "SELECT m.medicine_id, m.barcode, m.name, m.brand, m.strength, m.category, cp.unit_price, "
        "       m.requires_prescription, s.sellable_stock, s.below_reorder "
        "FROM MEDICINE m "
        "JOIN V_STOCK_BY_MEDICINE s ON s.medicine_id = m.medicine_id "
        "LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id "
    )
    args = ()
    if q:
        sql += (
            "WHERE m.name LIKE %s OR m.barcode LIKE %s OR m.category LIKE %s "
            "   OR m.medicine_id IN (SELECT mi.medicine_id "
            "                        FROM MEDICINE_INGREDIENT mi, INGREDIENT i "
            "                        WHERE i.ingredient_id = mi.ingredient_id AND i.name LIKE %s) "
        )
        args = (like(q),) * 4
    sql += "ORDER BY m.name"
    medicines = query(sql, args)
    # composition of every medicine, joined into "a, b, c" for the list
    names = {}
    for row in query("SELECT mi.medicine_id, i.name "
                     "FROM MEDICINE_INGREDIENT mi, INGREDIENT i "
                     "WHERE i.ingredient_id = mi.ingredient_id "
                     "ORDER BY i.name"):
        names.setdefault(row["medicine_id"], []).append(row["name"])
    for m in medicines:
        m["ingredients"] = ", ".join(names.get(m["medicine_id"], [])) or None
    return render_template("medicines/list.html", medicines=medicines, q=q)


@bp.route("/new", methods=["GET", "POST"])
@owner_required
def new():
    med = read_medicine_form(request.form) if request.method == "POST" else {}
    if request.method == "POST":
        try:
            if not med["name"] or not med["barcode"]:
                raise RuleError("Enter the barcode and the name.")
            if med["unit_price"] is None:
                raise RuleError("Enter the price.")
            # the medicine and its first price are saved together
            with transaction() as cur:
                run(cur,
                    "INSERT INTO MEDICINE (barcode, name, brand, dosage_form, strength, category, "
                    "                      requires_prescription, reorder_level) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (med["barcode"], med["name"], med["brand"], med["dosage_form"], med["strength"],
                     med["category"], med["requires_prescription"], med["reorder_level"]))
                medicine_id = cur.lastrowid
                rules.record_price(cur, medicine_id, med["unit_price"], session["employee_id"])
            flash(f"Medicine \"{med['name']}\" added. Now add its ingredients below.", "success")
            return redirect(url_for("medicines.edit", medicine_id=medicine_id))
        except (pymysql.MySQLError, RuleError) as e:
            flash(friendly_error(e), "danger")
    return render_template("medicines/form.html", med=med, is_new=True)


@bp.route("/<int:medicine_id>/edit", methods=["GET", "POST"])
@login_required
def edit(medicine_id):
    current = query_one(
        "SELECT m.*, cp.unit_price "
        "FROM MEDICINE m LEFT JOIN V_CURRENT_PRICE cp ON cp.medicine_id = m.medicine_id "
        "WHERE m.medicine_id = %s", (medicine_id,))
    if not current:
        abort(404)
    med = current
    if request.method == "POST" and not is_owner():
        # staff could otherwise switch off "requires prescription" or change a price
        flash("Only the owner can change a medicine.", "warning")
        return redirect(url_for("medicines.edit", medicine_id=medicine_id))
    if request.method == "POST":
        med = read_medicine_form(request.form)
        try:
            with transaction() as cur:
                run(cur,
                    "UPDATE MEDICINE "
                    "SET barcode = %s, name = %s, brand = %s, dosage_form = %s, strength = %s, "
                    "    category = %s, requires_prescription = %s, reorder_level = %s "
                    "WHERE medicine_id = %s",
                    (med["barcode"], med["name"], med["brand"], med["dosage_form"], med["strength"],
                     med["category"], med["requires_prescription"], med["reorder_level"],
                     medicine_id))
                # a new price is a new MEDICINE_PRICE_HISTORY row (owner only)
                if is_owner() and med["unit_price"] is not None:
                    rules.record_price(cur, medicine_id, med["unit_price"], session["employee_id"])
            flash("Medicine saved.", "success")
            return redirect(url_for("medicines.edit", medicine_id=medicine_id))
        except (pymysql.MySQLError, RuleError) as e:
            flash(friendly_error(e), "danger")
        med["medicine_id"] = medicine_id

    composition = query(
        "SELECT i.ingredient_id, i.name, mi.amount_mg "
        "FROM MEDICINE_INGREDIENT mi "
        "JOIN INGREDIENT i ON i.ingredient_id = mi.ingredient_id "
        "WHERE mi.medicine_id = %s "
        "ORDER BY i.name",
        (medicine_id,),
    )
    ingredients = query(
        "SELECT ingredient_id, name FROM INGREDIENT "
        "WHERE ingredient_id NOT IN (SELECT ingredient_id FROM MEDICINE_INGREDIENT "
        "                            WHERE medicine_id = %s) "
        "ORDER BY name",
        (medicine_id,),
    )
    return render_template("medicines/form.html", med=med, is_new=False,
                           composition=composition, ingredients=ingredients)


@bp.route("/<int:medicine_id>/delete", methods=["POST"])
@owner_required
def delete(medicine_id):
    try:
        execute("DELETE FROM MEDICINE WHERE medicine_id = %s", (medicine_id,))
        flash("Medicine deleted.", "success")
        return redirect(url_for("medicines.index"))
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
        return redirect(url_for("medicines.edit", medicine_id=medicine_id))


@bp.route("/<int:medicine_id>/ingredients/add", methods=["POST"])
@owner_required
def add_ingredient(medicine_id):
    try:
        execute(
            "INSERT INTO MEDICINE_INGREDIENT (medicine_id, ingredient_id, amount_mg) "
            "VALUES (%s, %s, %s)",
            (medicine_id, integer(request.form, "ingredient_id"),
             decimal(request.form, "amount_mg")),
        )
        flash("Ingredient added.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("medicines.edit", medicine_id=medicine_id))


@bp.route("/<int:medicine_id>/ingredients/<int:ingredient_id>/remove", methods=["POST"])
@owner_required
def remove_ingredient(medicine_id, ingredient_id):
    execute(
        "DELETE FROM MEDICINE_INGREDIENT WHERE medicine_id = %s AND ingredient_id = %s",
        (medicine_id, ingredient_id),
    )
    flash("Ingredient removed.", "success")
    return redirect(url_for("medicines.edit", medicine_id=medicine_id))
