"""
customer_orders_daily — Daily ETL pipeline
Extracts from raw_customer_orders, transforms, loads into warehouse_customer_orders.

THIS PIPELINE HAS A DELIBERATE BUG introduced in a recent commit:
  customer_id was cast to VARCHAR (str) instead of BIGINT (int)
  Target table expects BIGINT — this causes a DataError on INSERT
"""
import os
import sys
import json
import logging
import sqlite3
import traceback
from datetime import datetime, date
from pathlib import Path

import psycopg2
import psycopg2.extras

# ── Logging setup ────────────────────────────────────────────────────────────
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

run_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
log_path = LOG_DIR / f"customer_orders_daily_{run_ts}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.FileHandler(log_path),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger("customer_orders_daily")

# ── DB config ────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", "5432")),
    "dbname":   os.getenv("DB_NAME", "pipeline_db"),
    "user":     os.getenv("DB_USER", "pipeline_user"),
    "password": os.getenv("DB_PASSWORD", "pipeline_pass"),
}

JOB_DB_PATH = os.getenv("JOB_DB_PATH", str(Path(__file__).parent / "job_runs.db"))
PIPELINE_NAME = "customer_orders_daily"
RUN_DATE = date.fromisoformat(os.getenv("RUN_DATE", str(date.today())))


def get_pg_conn():
    return psycopg2.connect(**DB_CONFIG)


def get_job_db():
    conn = sqlite3.connect(JOB_DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS job_runs (
            job_run_id    INTEGER PRIMARY KEY AUTOINCREMENT,
            pipeline_name TEXT NOT NULL,
            status        TEXT NOT NULL,
            start_time    TEXT NOT NULL,
            end_time      TEXT,
            rows_processed INTEGER,
            error_message TEXT,
            triggered_by  TEXT DEFAULT 'scheduler',
            run_date      TEXT NOT NULL,
            log_file      TEXT
        )
    """)
    conn.commit()
    return conn


def record_job_start(job_db):
    cur = job_db.execute(
        """INSERT INTO job_runs (pipeline_name, status, start_time, run_date, log_file)
           VALUES (?, 'RUNNING', ?, ?, ?)""",
        (PIPELINE_NAME, datetime.now().isoformat(), str(RUN_DATE), str(log_path))
    )
    job_db.commit()
    return cur.lastrowid


def record_job_end(job_db, job_run_id, status, rows=None, error=None):
    job_db.execute(
        """UPDATE job_runs
           SET status=?, end_time=?, rows_processed=?, error_message=?
           WHERE job_run_id=?""",
        (status, datetime.now().isoformat(), rows, error, job_run_id)
    )
    job_db.commit()


# ── Pipeline steps ────────────────────────────────────────────────────────────

def extract(pg_conn, run_date):
    log.info(f"[EXTRACT] Reading raw_customer_orders for run_date={run_date}")
    with pg_conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("""
            SELECT order_id, customer_id, order_date, product_sku,
                   quantity, unit_price, status, created_at
            FROM raw_customer_orders
            WHERE order_date = %s
        """, (run_date,))
        rows = cur.fetchall()
    log.info(f"[EXTRACT] Found {len(rows)} rows for {run_date}")
    return rows


def transform(rows):
    log.info(f"[TRANSFORM] Applying transformations to {len(rows)} rows")
    transformed = []
    for row in rows:
        # ── BUG INTRODUCED IN COMMIT 87d21f ──────────────────────────────────
        # Previous correct code:
        #   customer_id = int(row["customer_id"])
        #
        # A developer "standardized" the customer ID format to include a prefix,
        # matching how the CRM system displays them in its UI ("CUST-1001").
        # But the warehouse target column is BIGINT — it cannot store "CUST-1001".
        # PostgreSQL raises: invalid input syntax for type bigint: "CUST-1001"
        # ─────────────────────────────────────────────────────────────────────
        customer_id = f"CUST-{row['customer_id']}"  # <-- THE BUG: should be int()

        order_total = float(row["quantity"]) * float(row["unit_price"])
        transformed.append({
            "order_id":    row["order_id"],
            "customer_id": customer_id,          # VARCHAR passed where BIGINT expected
            "order_date":  row["order_date"],
            "product_sku": row["product_sku"],
            "quantity":    row["quantity"],
            "unit_price":  row["unit_price"],
            "order_total": round(order_total, 2),
            "status":      row["status"],
            "run_date":    str(RUN_DATE),
        })
    log.info(f"[TRANSFORM] Transformation complete — {len(transformed)} rows ready")
    return transformed


def load(pg_conn, rows, run_date):
    log.info(f"[LOAD] Starting load of {len(rows)} rows into warehouse_customer_orders")
    log.info(f"[LOAD] Clearing existing data for run_date={run_date}")

    with pg_conn.cursor() as cur:
        cur.execute(
            "DELETE FROM warehouse_customer_orders WHERE run_date = %s",
            (run_date,)
        )
        log.info(f"[LOAD] Cleared {cur.rowcount} existing rows")

        log.info("[LOAD] Executing INSERT for first row as validation...")
        # Fails here — psycopg2 raises DataError when trying to insert VARCHAR into BIGINT
        cur.executemany("""
            INSERT INTO warehouse_customer_orders
                (order_id, customer_id, order_date, product_sku, quantity,
                 unit_price, order_total, status, run_date)
            VALUES
                (%(order_id)s, %(customer_id)s, %(order_date)s, %(product_sku)s,
                 %(quantity)s, %(unit_price)s, %(order_total)s, %(status)s, %(run_date)s)
        """, rows)

        pg_conn.commit()
    log.info(f"[LOAD] Successfully loaded {len(rows)} rows")
    return len(rows)


# ── Main ──────────────────────────────────────────────────────────────────────

def run():
    log.info(f"{'='*60}")
    log.info(f"Pipeline: {PIPELINE_NAME}")
    log.info(f"Run date: {RUN_DATE}")
    log.info(f"Log file: {log_path}")
    log.info(f"{'='*60}")

    job_db = get_job_db()
    job_run_id = record_job_start(job_db)
    log.info(f"[JOB] Registered as job_run_id={job_run_id}")

    pg_conn = None
    try:
        log.info("[CONNECT] Connecting to PostgreSQL...")
        pg_conn = get_pg_conn()
        log.info(f"[CONNECT] Connected to {DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}")

        rows = extract(pg_conn, RUN_DATE)
        if not rows:
            log.warning(f"[EXTRACT] No rows found for {RUN_DATE} — skipping load")
            record_job_end(job_db, job_run_id, "SUCCESS", rows=0)
            return 0

        transformed = transform(rows)
        loaded = load(pg_conn, transformed, RUN_DATE)

        record_job_end(job_db, job_run_id, "SUCCESS", rows=loaded)
        log.info(f"[JOB] Pipeline completed successfully — {loaded} rows loaded")
        return 0

    except psycopg2.errors.InvalidTextRepresentation as e:
        error_msg = (
            f"DataError: invalid input syntax for type bigint — "
            f"customer_id received VARCHAR, expected BIGINT. "
            f"Check recent commits to pipeline/customer_orders_daily.py transform() function. "
            f"Raw error: {e}"
        )
        log.error(f"[LOAD] {error_msg}")
        log.error(f"[LOAD] Traceback:\n{traceback.format_exc()}")
        if pg_conn:
            pg_conn.rollback()
        record_job_end(job_db, job_run_id, "FAILED", error=error_msg)
        log.info(f"[JOB] Pipeline FAILED — job_run_id={job_run_id}")
        return 1

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        log.error(f"[PIPELINE] Unexpected error: {error_msg}")
        log.error(traceback.format_exc())
        if pg_conn:
            pg_conn.rollback()
        record_job_end(job_db, job_run_id, "FAILED", error=error_msg)
        return 1

    finally:
        if pg_conn:
            pg_conn.close()
        job_db.close()


if __name__ == "__main__":
    sys.exit(run())
