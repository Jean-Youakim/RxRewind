"""Ingredients and ingredient-level interactions.

Interactions are stored once per ingredient pair with ingredient_a_id < ingredient_b_id
(enforced by a CHECK), so the two ids are sorted before inserting.
"""
import pymysql
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..auth import login_required
from ..db import execute, friendly_error, query
from ..utils import integer, text

bp = Blueprint("ingredients", __name__, url_prefix="/ingredients")


@bp.route("")
@login_required
def index():
    ingredients = query(
        "SELECT i.ingredient_id, i.name, COUNT(mi.medicine_id) AS medicine_count "
        "FROM INGREDIENT i "
        "LEFT JOIN MEDICINE_INGREDIENT mi ON mi.ingredient_id = i.ingredient_id "
        "GROUP BY i.ingredient_id, i.name "
        "ORDER BY i.name"
    )
    interactions = query(
        "SELECT ii.ingredient_a_id, ii.ingredient_b_id, a.name AS name_a, b.name AS name_b, "
        "       ii.severity, ii.description "
        "FROM INGREDIENT_INTERACTION ii "
        "JOIN INGREDIENT a ON a.ingredient_id = ii.ingredient_a_id "
        "JOIN INGREDIENT b ON b.ingredient_id = ii.ingredient_b_id "
        "ORDER BY CASE ii.severity WHEN 'major' THEN 1 WHEN 'moderate' THEN 2 ELSE 3 END, a.name, b.name"
    )
    return render_template("ingredients.html", ingredients=ingredients, interactions=interactions)


@bp.route("/add", methods=["POST"])
@login_required
def add():
    try:
        execute("INSERT INTO INGREDIENT (name) VALUES (%s)", (text(request.form, "name"),))
        flash("Ingredient added.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("ingredients.index"))


@bp.route("/<int:ingredient_id>/delete", methods=["POST"])
@login_required
def delete(ingredient_id):
    try:
        execute("DELETE FROM INGREDIENT WHERE ingredient_id = %s", (ingredient_id,))
        flash("Ingredient deleted.", "success")
    except pymysql.MySQLError as e:
        flash(friendly_error(e), "danger")
    return redirect(url_for("ingredients.index"))


@bp.route("/interactions/add", methods=["POST"])
@login_required
def add_interaction():
    first = integer(request.form, "ingredient_1")
    second = integer(request.form, "ingredient_2")
    if not first or not second:
        flash("Choose two ingredients.", "warning")
        return redirect(url_for("ingredients.index"))
    if first == second:
        flash("Choose two different ingredients.", "warning")
        return redirect(url_for("ingredients.index"))
    a_id, b_id = sorted((first, second))
    try:
        execute(
            "INSERT INTO INGREDIENT_INTERACTION (ingredient_a_id, ingredient_b_id, severity, description) "
            "VALUES (%s, %s, %s, %s)",
            (a_id, b_id, request.form.get("severity"), text(request.form, "description")),
        )
        flash("Interaction added. It now applies to every medicine containing these ingredients.",
              "success")
    except pymysql.MySQLError as e:
        if e.args and e.args[0] == 1062:
            flash("This interaction is already recorded.", "warning")
        else:
            flash(friendly_error(e), "danger")
    return redirect(url_for("ingredients.index"))


@bp.route("/interactions/<int:a_id>/<int:b_id>/remove", methods=["POST"])
@login_required
def remove_interaction(a_id, b_id):
    execute(
        "DELETE FROM INGREDIENT_INTERACTION WHERE ingredient_a_id = %s AND ingredient_b_id = %s",
        (a_id, b_id),
    )
    flash("Interaction removed.", "success")
    return redirect(url_for("ingredients.index"))
