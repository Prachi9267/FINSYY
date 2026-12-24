import json
import os
import re

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def connect():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not configured.")

    return psycopg.connect(
        database_url,
        row_factory=dict_row,
        connect_timeout=15,
    )


def normalize_merchant_key(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().upper()


def normalize_category_name(value):
    category = str(value or "").strip()

    if category.lower() in {"unclassified", "other"}:
        return "Others"

    return category or "Others"


def normalize_category_totals(values):
    if isinstance(values, str):
        values = json.loads(values)

    normalized = {}

    for category, amount in (values or {}).items():
        name = normalize_category_name(category)
        normalized[name] = round(
            normalized.get(name, 0.0) + float(amount or 0),
            2,
        )

    return normalized


def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS monthly_summary (
                month TEXT PRIMARY KEY,
                highest_transaction DOUBLE PRECISION NOT NULL,
                highest_category TEXT NOT NULL,
                most_expensive_category TEXT NOT NULL,
                most_expensive_category_amount DOUBLE PRECISION NOT NULL,
                category_totals JSONB NOT NULL,
                broad_category_totals JSONB NOT NULL,
                saved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS merchant_categories (
                merchant_key TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                category TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def get_merchant_categories(as_list=False):
    with connect() as conn:
        rows = conn.execute("""
            SELECT merchant_key, display_name, category, created_at, updated_at
            FROM merchant_categories
            ORDER BY display_name
        """).fetchall()

    if as_list:
        return [
            {
                "merchant_key": row["merchant_key"],
                "display_name": row["display_name"],
                "category": normalize_category_name(row["category"]),
                "created_at": row["created_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat(),
            }
            for row in rows
        ]

    return {
        row["merchant_key"]: normalize_category_name(row["category"]) for row in rows
    }


def save_merchant_category(merchant_key, display_name, category):
    key = normalize_merchant_key(merchant_key)
    name = str(display_name or key).strip()
    assigned_category = normalize_category_name(category)

    if not key or not assigned_category:
        raise ValueError("Merchant key and category are required.")

    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO merchant_categories (
                merchant_key, display_name, category
            )
            VALUES (%s, %s, %s)
            ON CONFLICT (merchant_key) DO UPDATE SET
                display_name = EXCLUDED.display_name,
                category = EXCLUDED.category,
                updated_at = CURRENT_TIMESTAMP
            RETURNING merchant_key, display_name, category, updated_at
            """,
            (key, name, assigned_category),
        ).fetchone()

    return {
        "saved": True,
        "merchant_key": row["merchant_key"],
        "display_name": row["display_name"],
        "category": normalize_category_name(row["category"]),
        "updated_at": row["updated_at"].isoformat(),
    }


def save_month(data, overwrite=False):
    category_totals = normalize_category_totals(data["category_totals"])

    with connect() as conn:
        exists = conn.execute(
            "SELECT month FROM monthly_summary WHERE month = %s",
            (data["month"],),
        ).fetchone()

        if exists and not overwrite:
            raise ValueError(
                "A summary for this month already exists. "
                "Confirm replacement to overwrite it."
            )

        conn.execute(
            """
            INSERT INTO monthly_summary (
                month,
                highest_transaction,
                highest_category,
                most_expensive_category,
                most_expensive_category_amount,
                category_totals,
                broad_category_totals,
                saved_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (month) DO UPDATE SET
                highest_transaction = EXCLUDED.highest_transaction,
                highest_category = EXCLUDED.highest_category,
                most_expensive_category = EXCLUDED.most_expensive_category,
                most_expensive_category_amount =
                    EXCLUDED.most_expensive_category_amount,
                category_totals = EXCLUDED.category_totals,
                broad_category_totals = EXCLUDED.broad_category_totals,
                saved_at = CURRENT_TIMESTAMP
            """,
            (
                data["month"],
                float(data["highest_transaction"]),
                normalize_category_name(data["highest_category"]),
                normalize_category_name(data["most_expensive_category"]),
                float(data["most_expensive_category_amount"]),
                Jsonb(category_totals),
                Jsonb(data["broad_category_totals"]),
            ),
        )

    return {"saved": True, "month": data["month"]}


def row_to_dict(row):
    if not row:
        return None

    category_totals = normalize_category_totals(row["category_totals"])

    broad_totals = row["broad_category_totals"]

    if isinstance(broad_totals, str):
        broad_totals = json.loads(broad_totals)

    saved_at = row["saved_at"]

    return {
        "month": row["month"],
        "highest_transaction": row["highest_transaction"],
        "highest_category": normalize_category_name(row["highest_category"]),
        "most_expensive_category": normalize_category_name(
            row["most_expensive_category"]
        ),
        "most_expensive_category_amount": row["most_expensive_category_amount"],
        "category_totals": category_totals,
        "broad_category_totals": broad_totals,
        "saved_at": saved_at.isoformat() if saved_at else None,
    }


def get_history():
    with connect() as conn:
        rows = conn.execute("""
            SELECT *
            FROM monthly_summary
            ORDER BY month
        """).fetchall()

    return [row_to_dict(row) for row in rows]


def get_month(month):
    with connect() as conn:
        row = conn.execute(
            """
            SELECT *
            FROM monthly_summary
            WHERE month = %s
            """,
            (month,),
        ).fetchone()

    return row_to_dict(row)


def delete_month(month):
    with connect() as conn:
        row = conn.execute(
            """
            DELETE FROM monthly_summary
            WHERE month = %s
            RETURNING month
            """,
            (month,),
        ).fetchone()

    return row is not None


def compare_months(month1, month2):
    a = get_month(month1)
    b = get_month(month2)

    if not a or not b:
        return {"month1": a, "month2": b, "categories": []}

    categories = sorted(set(a["category_totals"]) | set(b["category_totals"]))

    return {
        "month1": month1,
        "month2": month2,
        "categories": [
            {
                "category": category,
                "month1_amount": a["category_totals"].get(category, 0),
                "month2_amount": b["category_totals"].get(category, 0),
            }
            for category in categories
        ],
    }
