"""RxRewind Flask application factory."""
import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, session

from . import db


def create_app():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ["FLASK_SECRET_KEY"]
    app.teardown_appcontext(db.close_db)

    from . import auth
    from .routes import (batches, dashboard, doctors, employees, ingredients, medicines,
                         patients, prescriptions, purchase_orders, recalls, sales,
                         suppliers, timetravel)
    for module in (auth, dashboard, medicines, ingredients, suppliers, patients, doctors,
                   employees, purchase_orders, batches, sales, prescriptions, recalls,
                   timetravel):
        app.register_blueprint(module.bp)

    @app.after_request
    def carry_sql_across_redirect(response):
        # after a POST that redirects, keep its SQL so the next page can show it
        if response.status_code in (301, 302, 303) and g.get("sql_log"):
            session["carry_sql"] = [s[:800] for s in g.sql_log[-10:]]
        return response

    @app.context_processor
    def template_globals():
        return {
            "sql_log": g.get("sql_log", []),
            "sql_log_carried": session.pop("carry_sql", []),
            "is_owner": session.get("role") == "owner",
        }

    @app.template_filter("money")
    def money(value):
        if value is None:
            return "-"
        return f"${Decimal(value):,.2f}"

    @app.template_filter("yesno")
    def yesno(value):
        return "Yes" if value else "No"

    return app
