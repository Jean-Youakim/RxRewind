"""Suppliers: simple CRUD with search."""
import pymysql
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..auth import login_required
from ..db import execute, friendly_error, query, query_one
from ..utils import like, text

bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")

CFG = {
    "title": "Suppliers", "singular": "supplier", "endpoint": "suppliers", "id_key": "supplier_id",
    "columns": [("name", "Name"), ("phone", "Phone"), ("address", "Address"), ("po_count", "Purchase orders")],
    "fields": [("name", "Company name", True, 100), ("phone", "Phone", False, 30),
               ("address", "Address", False, 200)],
    "row_links": [("Purchase orders", "/purchase-orders?supplier_id=")],
}


def read_form():
    return {"name": text(request.form, "name"), "phone": text(request.form, "phone"),
            "address": text(request.form, "address")}


@bp.route("")
@login_required
def index():
    q = request.args.get("q", "").strip()
    rows = query(
        "SELECT s.supplier_id, s.name, s.phone, s.address, COUNT(po.po_id) AS po_count "
        "FROM SUPPLIER s "
        "LEFT JOIN PURCHASE_ORDER po ON po.supplier_id = s.supplier_id "
        "WHERE s.name LIKE %s OR s.phone LIKE %s OR s.address LIKE %s "
        "GROUP BY s.supplier_id, s.name, s.phone, s.address "
        "ORDER BY s.name",
        (like(q), like(q), like(q)),
    )
    return render_template("people/list.html", cfg=CFG, rows=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    row = {}
    if request.method == "POST":
        row = read_form()
        try:
            execute("INSERT INTO SUPPLIER (name, phone, address) VALUES (%s, %s, %s)",
                    (row["name"], row["phone"], row["address"]))
            flash("Supplier added.", "success")
            return redirect(url_for("suppliers.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=True)


@bp.route("/<int:row_id>/edit", methods=["GET", "POST"])
@login_required
def edit(row_id):
    row = query_one("SELECT * FROM SUPPLIER WHERE supplier_id = %s", (row_id,))
    if not row:
        abort(404)
    if request.method == "POST":
        row = read_form()
        row["supplier_id"] = row_id
        try:
            execute("UPDATE SUPPLIER SET name = %s, phone = %s, address = %s WHERE supplier_id = %s",
                    (row["name"], row["phone"], row["address"], row_id))
            flash("Supplier saved.", "success")
            return redirect(url_for("suppliers.index"))
        except pymysql.MySQLError as e:
            flash(friendly_error(e), "danger")
    return render_template("people/form.html", cfg=CFG, row=row, is_new=False)


@bp.route("/<int:row_id>/delete", methods=["POST"])
@login_required
def delete(row_id):
    try:
        execute("DELETE FROM SUPPLIER WHERE supplier_id = %s", (row_id,))
        flash("Supplier deleted.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("suppliers.index"))
