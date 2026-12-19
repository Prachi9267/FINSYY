import json
import os
import sqlite3
from pathlib import Path

def db_path():
    # On Render, mount a persistent disk at /var/data and set DB_PATH=/var/data/finsyy.db.
    return os.getenv("DB_PATH", str(Path(__file__).parent / "finsyy.db"))

def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS monthly_summary (
                month TEXT PRIMARY KEY,
                highest_transaction REAL NOT NULL,
                highest_category TEXT NOT NULL,
                most_expensive_category TEXT NOT NULL,
                most_expensive_category_amount REAL NOT NULL,
                category_totals_json TEXT NOT NULL,
                broad_category_totals_json TEXT NOT NULL,
                saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

def save_month(data, overwrite=False):
    with connect() as conn:
        exists = conn.execute("SELECT month FROM monthly_summary WHERE month=?", (data["month"],)).fetchone()
        if exists and not overwrite:
            raise ValueError("A summary for this month already exists. Confirm replacement to overwrite it.")
        conn.execute("""
            INSERT INTO monthly_summary (
                month, highest_transaction, highest_category,
                most_expensive_category, most_expensive_category_amount,
                category_totals_json, broad_category_totals_json, saved_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(month) DO UPDATE SET
                highest_transaction=excluded.highest_transaction,
                highest_category=excluded.highest_category,
                most_expensive_category=excluded.most_expensive_category,
                most_expensive_category_amount=excluded.most_expensive_category_amount,
                category_totals_json=excluded.category_totals_json,
                broad_category_totals_json=excluded.broad_category_totals_json,
                saved_at=CURRENT_TIMESTAMP
        """, (
            data["month"], float(data["highest_transaction"]), str(data["highest_category"]),
            str(data["most_expensive_category"]), float(data["most_expensive_category_amount"]),
            json.dumps(data["category_totals"]), json.dumps(data["broad_category_totals"])
        ))
    return {"saved": True, "month": data["month"]}

def row_to_dict(row):
    if not row:
        return None
    return {
        "month": row["month"],
        "highest_transaction": row["highest_transaction"],
        "highest_category": row["highest_category"],
        "most_expensive_category": row["most_expensive_category"],
        "most_expensive_category_amount": row["most_expensive_category_amount"],
        "category_totals": json.loads(row["category_totals_json"]),
        "broad_category_totals": json.loads(row["broad_category_totals_json"]),
        "saved_at": row["saved_at"],
    }

def get_history():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM monthly_summary ORDER BY month").fetchall()
    return [row_to_dict(r) for r in rows]

def get_month(month):
    with connect() as conn:
        row = conn.execute("SELECT * FROM monthly_summary WHERE month=?", (month,)).fetchone()
    return row_to_dict(row)

def compare_months(month1, month2):
    a, b = get_month(month1), get_month(month2)
    if not a or not b:
        return {"month1": a, "month2": b, "categories": []}
    cats = sorted(set(a["category_totals"]) | set(b["category_totals"]))
    return {
        "month1": month1,
        "month2": month2,
        "categories": [
            {"category": c, "month1_amount": a["category_totals"].get(c, 0),
             "month2_amount": b["category_totals"].get(c, 0)}
            for c in cats
        ]
    }
