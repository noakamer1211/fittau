# db.py - חיבור לבסיס הנתונים MySQL.
# הקובץ זהה לקובץ db.py מתרגול 6 בקורס: פונקציות עזר להרצת שאילתות.
# הפונקציה insert_unique בסוף הקובץ היא מתרגול 7.
from contextlib import contextmanager
import mysql.connector
from flask import current_app, g
from mysql.connector import IntegrityError, errorcode


def get_db():
    """פותח חיבור אחד לבסיס הנתונים לכל בקשה (request), ושומר אותו ב-g."""
    if "db" not in g:
        g.db = mysql.connector.connect(
            **current_app.config["DB_CONFIG"],
            autocommit=True,
        )
    return g.db


def close_db(exc=None):
    """סוגר את החיבור בסוף הבקשה."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)


@contextmanager
def get_cursor():
    cursor = get_db().cursor(dictionary=True, buffered=True)
    try:
        yield cursor
    finally:
        cursor.close()


def query(sql, params=()):
    """מחזיר את כל השורות של שאילתת SELECT (רשימה של מילונים)."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def query_one(sql, params=()):
    """מחזיר שורה אחת (או None אם אין)."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=()):
    """מריץ UPDATE או DELETE ומחזיר כמה שורות השתנו."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def insert(sql, params=()):
    """מריץ INSERT ומחזיר את המזהה של השורה החדשה."""
    with get_cursor() as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def insert_unique(sql, params):
    """מריץ INSERT. מחזיר True אם השורה נשמרה, ו-False אם כבר יש שורה עם אותו מפתח.
    כל שגיאה אחרת נזרקת הלאה, כדי שלא נציג אותה בטעות ככפילות."""
    try:
        execute(sql, params)
    except IntegrityError as error:
        if error.errno != errorcode.ER_DUP_ENTRY:
            raise
        return False
    return True
