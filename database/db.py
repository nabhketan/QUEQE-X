import sqlite3
from pathlib import Path
from flask import g
from werkzeug.security import check_password_hash, generate_password_hash
from config import Config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def _dict_factory(cursor, row):
    """Convert sqlite3.Row into a plain dict for JSON serialization and DB portability."""
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


def get_db():
    """Return a per-request database connection."""
    if "db" not in g:
        conn = sqlite3.connect(Config.SQLITE_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = _dict_factory
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_db(query, args=(), one=False):
    cur = get_db().execute(query, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute_db(query, args=()):
    db = get_db()
    cur = db.execute(query, args)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


def _column_exists(conn, table_name, column_name):
    cols = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return any(c["name"] == column_name for c in cols)


def _run_migrations(conn):
    """Safely migrate existing databases without losing data."""
    if not _column_exists(conn, "Students", "is_email_verified"):
        conn.execute("ALTER TABLE Students ADD COLUMN is_email_verified INTEGER NOT NULL DEFAULT 1")

    if not _column_exists(conn, "Admins", "is_email_verified"):
        conn.execute("ALTER TABLE Admins ADD COLUMN is_email_verified INTEGER NOT NULL DEFAULT 1")

    added_default_col = False
    if not _column_exists(conn, "Admins", "is_default_password"):
        conn.execute("ALTER TABLE Admins ADD COLUMN is_default_password INTEGER NOT NULL DEFAULT 1")
        added_default_col = True

    # Migrate legacy admin@queqex.edu email to official queqex@gmail.com without touching username/password
    conn.execute(
        "UPDATE Admins SET email = 'queqex@gmail.com', is_email_verified = 1 WHERE email = 'admin@queqex.edu'"
    )

    # Reset existing default admin account ('admin') from old 'Admin@123' to 'admin@123' once
    admin_row = conn.execute(
        "SELECT id, username, password_hash FROM Admins WHERE role = 'admin' ORDER BY id LIMIT 1"
    ).fetchone()
    if admin_row and (added_default_col or check_password_hash(admin_row["password_hash"], "Admin@123")):
        conn.execute(
            "UPDATE Admins SET username = 'admin', password_hash = ?, is_default_password = 1 WHERE id = ?",
            (generate_password_hash("admin@123"), admin_row["id"]),
        )

    # Migrate Orders.student_id to nullable ON DELETE SET NULL so analytics survive student deletion
    orders_cols = conn.execute("PRAGMA table_info(Orders)").fetchall()
    stu_col = next((c for c in orders_cols if c["name"] == "student_id"), None)
    if stu_col and stu_col["notnull"] == 1:
        conn.commit()
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
            """
            BEGIN;
            CREATE TABLE Orders_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT NOT NULL UNIQUE,
                token_number TEXT NOT NULL UNIQUE,
                student_id INTEGER,
                status TEXT NOT NULL DEFAULT 'Order Placed',
                payment_method TEXT NOT NULL DEFAULT 'Cash at Canteen',
                payment_status TEXT NOT NULL DEFAULT 'Pending',
                total_amount REAL NOT NULL,
                estimated_wait_minutes INTEGER NOT NULL DEFAULT 10,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                accepted_at TEXT,
                preparing_at TEXT,
                ready_at TEXT,
                completed_at TEXT,
                cancelled_at TEXT,
                FOREIGN KEY (student_id) REFERENCES Students(id) ON DELETE SET NULL
            );
            INSERT INTO Orders_new SELECT * FROM Orders;
            DROP TABLE Orders;
            ALTER TABLE Orders_new RENAME TO Orders;
            COMMIT;
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")


def init_db():
    """Create tables if they do not exist and run safe schema migrations."""
    import os
    db_dir = os.path.dirname(os.path.abspath(Config.SQLITE_PATH))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(Config.SQLITE_PATH)
    conn.row_factory = _dict_factory
    conn.execute("PRAGMA foreign_keys = ON;")
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    _run_migrations(conn)
    conn.commit()
    conn.close()
