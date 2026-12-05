"""Small helpers to read HTML form values (empty field -> None)."""
from datetime import date
from decimal import Decimal, InvalidOperation


def text(form, name):
    value = (form.get(name) or "").strip()
    return value or None


def integer(form, name):
    value = (form.get(name) or "").strip()
    try:
        return int(value) if value else None
    except ValueError:
        return None


def decimal(form, name):
    value = (form.get(name) or "").strip()
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


def iso_date(value):
    """'2026-12-04' -> the same string; anything that is not a real date -> ''."""
    try:
        return date.fromisoformat((value or "").strip()).isoformat()
    except ValueError:
        return ""


def checkbox(form, name):
    return form.get(name) in ("on", "1", "true")


def like(term):
    """Wrap a search term for LIKE, escaping the LIKE wildcards in user input."""
    term = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{term}%"
