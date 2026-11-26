"""
db.py - Database helpers.

One MySQL connection per HTTP request (stored in Flask's `g`), closed
automatically at the end of the request.

autocommit=True: single statements are saved immediately. Multi-step
operations (booking, cancelling, rescheduling, payments, adding a doctor)
call db.start_transaction() and then commit() / rollback() explicitly.

All SQL uses %s placeholders, so values are escaped by the driver
(protection against SQL injection).
"""
import mysql.connector
from flask import current_app, g, has_app_context


def connect(cfg):
    """Open a new connection from a config mapping (also used by the scheduler)."""
    return mysql.connector.connect(
        host=cfg["MYSQL_HOST"], port=cfg["MYSQL_PORT"], user=cfg["MYSQL_USER"],
        password=cfg["MYSQL_PASSWORD"], database=cfg["MYSQL_DB"], autocommit=True,
    )


def get_db():
    """Return this request's connection, creating it on first use."""
    if "db" not in g:
        g.db = connect(current_app.config)
    return g.db


def close_db(exception=None):
    db = g.pop("db", None) if has_app_context() else None
    if db is not None:
        db.close()


def query_all(sql, params=()):
    """SELECT -> list of dict rows."""
    cur = get_db().cursor(dictionary=True)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def query_one(sql, params=()):
    """SELECT -> first row as dict, or None."""
    rows = query_all(sql, params)
    return rows[0] if rows else None


def query_value(sql, params=(), default=0):
    """SELECT returning a single value, e.g. COUNT(*)."""
    cur = get_db().cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    cur.close()
    return row[0] if row and row[0] is not None else default


def execute(sql, params=()):
    """INSERT / UPDATE / DELETE -> (lastrowid, rowcount)."""
    cur = get_db().cursor()
    cur.execute(sql, params)
    result = (cur.lastrowid, cur.rowcount)
    cur.close()
    return result
