"""Stage 4 query benchmark: seed ~100k orders and EXPLAIN ANALYZE hot queries.

Run against a disposable database (never the live one):

    set DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/stefab_test
    venv\\Scripts\\python.exe scripts\\bench_stage4_queries.py

Every query is executed once to warm the cache and then measured; the median
runtime is reported. Anything above 1 second is flagged SLOW (the Stage 4 rule
is to change the schema only for measured slow paths).
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys

import psycopg2
from psycopg2.extras import RealDictCursor


def dsn_from_env() -> str:
    raw = os.getenv("MIGRATION_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not raw:
        print("DATABASE_URL is not set.", file=sys.stderr)
        raise SystemExit(2)
    return raw.replace("postgresql+psycopg2://", "postgresql://")


SEED_ORDERS = 100_000

SEED_SQL = """
INSERT INTO orders (
    machine_id, region_id, segment_id, branch_id, order_date,
    quantity, unit_price_at_sale, status, created_at, updated_at
)
SELECT
    (SELECT id FROM machines ORDER BY id OFFSET mod(g, (SELECT count(*) FROM machines)) LIMIT 1),
    (SELECT id FROM regions ORDER BY id OFFSET mod(g, (SELECT count(*) FROM regions)) LIMIT 1),
    (SELECT id FROM customer_segments ORDER BY id OFFSET mod(g, (SELECT count(*) FROM customer_segments)) LIMIT 1),
    (SELECT id FROM branches ORDER BY id OFFSET mod(g, (SELECT count(*) FROM branches)) LIMIT 1),
    CURRENT_DATE - (mod(g, 900) || ' days')::interval,
    1 + mod(g, 25),
    250000 + mod(g, 40000),
    'completed',
    now(),
    now()
FROM generate_series(1, %s) AS g
"""

QUERIES = [
    (
        "orders page (branch filter, newest first)",
        """
        SELECT o.id, o.order_date, o.quantity
        FROM orders o
        WHERE o.branch_id = 2
        ORDER BY o.order_date DESC, o.id DESC
        LIMIT 25
        """,
    ),
    (
        "orders count (branch filter)",
        "SELECT count(*) FROM orders o WHERE o.branch_id = 2",
    ),
    (
        "orders page (machine + date range)",
        """
        SELECT o.id, o.order_date, o.quantity
        FROM orders o
        WHERE o.machine_id = 1 AND o.order_date >= CURRENT_DATE - 90
        ORDER BY o.order_date DESC, o.id DESC
        LIMIT 25
        """,
    ),
    (
        "dashboard category sales (join + group)",
        """
        SELECT c.name, sum(o.quantity) AS total_qty
        FROM machines m
        JOIN categories c ON m.category_id = c.id
        JOIN orders o ON m.id = o.machine_id
        GROUP BY c.name
        """,
    ),
    (
        "dashboard monthly series (date_trunc group)",
        """
        SELECT date_trunc('month', o.order_date) AS month_dt, sum(o.quantity) AS qty
        FROM orders o
        GROUP BY month_dt
        ORDER BY month_dt
        """,
    ),
    (
        "dashboard inventory snapshots (branch join)",
        """
        SELECT i.id, i.machine_id, i.as_of_date, i.current_stock
        FROM inventory_levels i
        JOIN machines m ON i.machine_id = m.id
        WHERE i.branch_id = 2
        ORDER BY m.id, i.as_of_date DESC, i.id DESC
        """,
    ),
    (
        "dashboard latest snapshot per machine (DISTINCT ON)",
        """
        SELECT DISTINCT ON (i.machine_id) i.id, i.machine_id, i.as_of_date, i.current_stock
        FROM inventory_levels i
        JOIN machines m ON i.machine_id = m.id
        WHERE i.branch_id = 2
        ORDER BY i.machine_id, i.as_of_date DESC, i.id DESC
        """,
    ),
    (
        "forecast series for one machine (group by month)",
        """
        SELECT date_trunc('month', f.forecast_month) AS month_dt, sum(f.predicted_qty) AS qty
        FROM forecast_results f
        WHERE f.machine_id = 1
        GROUP BY month_dt
        ORDER BY month_dt
        """,
    ),
    (
        "future forecast aggregate (dashboard)",
        """
        SELECT date_trunc('month', f.forecast_month) AS month_dt, sum(f.predicted_qty) AS qty
        FROM forecast_results f
        WHERE f.forecast_month >= CURRENT_DATE
        GROUP BY month_dt
        ORDER BY month_dt
        """,
    ),
    (
        "audit history filtered feed",
        """
        SELECT id, timestamp, action, resource, result, branch_id
        FROM audit_logs
        WHERE action = 'LOGIN_SUCCESS'
        ORDER BY timestamp DESC
        LIMIT 200
        """,
    ),
    (
        "orders by region analytics",
        """
        SELECT r.name, sum(o.quantity) AS units, sum(o.quantity * o.unit_price_at_sale) AS revenue
        FROM orders o
        JOIN regions r ON r.id = o.region_id
        GROUP BY r.name
        ORDER BY units DESC
        """,
    ),
]


def ensure_orders(cur) -> int:
    cur.execute("SELECT count(*) AS n FROM orders")
    existing = cur.fetchone()["n"]
    if existing >= SEED_ORDERS:
        print(f"Orders already present: {existing:,} (target {SEED_ORDERS:,})")
        return existing
    missing = SEED_ORDERS - existing
    print(f"Seeding {missing:,} synthetic orders (existing {existing:,}) ...")
    cur.execute(SEED_SQL, (missing,))
    cur.execute("ANALYZE orders")
    cur.execute("SELECT count(*) AS n FROM orders")
    total = cur.fetchone()["n"]
    print(f"Orders after seed: {total:,}")
    return total


INVENTORY_SEED_SQL = """
INSERT INTO inventory_levels (
    machine_id, branch_id, current_stock, in_production, safety_stock, as_of_date
)
SELECT m.id, b.id, 5 + mod(m.id * b.id + d, 30), mod(d, 3), 5, CURRENT_DATE - d
FROM machines m
CROSS JOIN branches b
CROSS JOIN generate_series(0, 1094) AS d
"""


def ensure_inventory_history(cur) -> int:
    """Three years of daily snapshots per machine/branch (dashboard reads them)."""
    cur.execute("SELECT count(*) AS n FROM inventory_levels")
    existing = cur.fetchone()["n"]
    if existing >= 1000:
        print(f"Inventory snapshots already present: {existing:,}")
        return existing
    cur.execute(INVENTORY_SEED_SQL)
    cur.execute("ANALYZE inventory_levels")
    cur.execute("SELECT count(*) AS n FROM inventory_levels")
    total = cur.fetchone()["n"]
    print(f"Inventory snapshots after seed: {total:,}")
    return total


def explain(cur, sql: str) -> float:
    cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql)
    plan = cur.fetchone()["QUERY PLAN"][0]
    return float(plan["Execution Time"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--orders", type=int, default=SEED_ORDERS)
    args = parser.parse_args()

    conn = psycopg2.connect(dsn_from_env())
    conn.autocommit = True
    slow = []
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            total = ensure_orders(cur)
            ensure_inventory_history(cur)
            cur.execute(
                "SELECT relname, n_live_tup FROM pg_stat_user_tables "
                "WHERE relname IN ('orders','inventory_levels','forecast_results','audit_logs') "
                "ORDER BY relname"
            )
            print("Row estimates:", ", ".join(f"{r['relname']}={r['n_live_tup']:,}" for r in cur.fetchall()))
            print()
            print(f"{'query':52} {'median ms':>10}  verdict")
            print("-" * 82)
            for name, sql in QUERIES:
                explain(cur, sql)  # warm-up
                samples = [explain(cur, sql) for _ in range(3)]
                median = statistics.median(samples)
                verdict = "SLOW >1s" if median > 1000 else "ok"
                if median > 1000:
                    slow.append((name, median))
                print(f"{name:52} {median:10.1f}  {verdict}")
    finally:
        conn.close()

    print()
    if slow:
        print(f"RESULT: {len(slow)} query path(s) over 1s at {total:,} orders:")
        for name, median in slow:
            print(f"  SLOW: {name} ({median:.0f} ms)")
        return 1
    print(f"RESULT: no measured query path exceeded 1s at {total:,} orders.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
