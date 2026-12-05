"""RxRewind Flask application factory."""
import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, session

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

    @app.context_processor
    def template_globals():
        return {
            "is_owner": session.get("role") == "owner",
        }

    @app.template_filter("money")
    def money(value):
        if value is None:
            return "-"
        return f"${Decimal(value):,.2f}"

    return app
