"""Actually execute equivalent DDL on an ephemeral database and time it.

Default engine: ephemeral SQLite (stdlib, zero setup) with a synthetic table.
If DATABASE_URL is set and psycopg is installed, the same DDL timing runs on
Postgres instead. SQLite timings are a relative signal, not a Postgres lock
measurement — reports label the engine honestly.
"""
import os
import sqlite3
import time
from dataclasses import dataclass


@dataclass
class Timing:
    operation: str
    sql: str
    rows: int
    millis: float
    engine: str
    note: str = ""


def _ddl_for(op):
    model = str(op.kwargs.get("model_name") or op.kwargs.get("name") or "sample").lower()
    table = f"app_{model}"
    if op.name in ("AddIndex", "AddIndexConcurrently"):
        return f"CREATE INDEX idx_{table}_demo ON {table} (name)"
    if op.name == "AddField":
        col = str(op.kwargs.get("name") or "new_col")
        return f"ALTER TABLE {table} ADD COLUMN {col} TEXT"
    if op.name == "RemoveField":
        col = str(op.kwargs.get("name") or "name")
        return f"ALTER TABLE {table} DROP COLUMN {col}"
    if op.name == "RunSQL" and op.raw_sql:
        return op.raw_sql.strip().rstrip(";")
    return None


def run_timings(mig, rows=50000):
    """Time equivalent DDL for each operation on a synthetic table."""
    url = os.environ.get("DATABASE_URL", "")
    if url.startswith("postgres"):
        try:
            return _run_postgres(mig, rows, url)
        except Exception as exc:  # fall back, labelled
            timings = _run_sqlite(mig, rows)
            for t in timings:
                t.note = f"Postgres unavailable ({type(exc).__name__}); SQLite timing shown"
            return timings
    return _run_sqlite(mig, rows)


def _seed_sqlite(conn, rows):
    conn.execute("CREATE TABLE app_sample (id INTEGER PRIMARY KEY, name TEXT, email TEXT, legacy_note TEXT, status TEXT)")
    conn.executemany(
        "INSERT INTO app_sample (name, email, legacy_note, status) VALUES (?, ?, ?, ?)",
        [(f"user{i}", f"user{i}@example.com", "note", "new") for i in range(rows)],
    )
    conn.commit()


def _run_sqlite(mig, rows):
    timings = []
    for op in mig.operations:
        sql = _ddl_for(op)
        if not sql:
            continue
        # Map the demo table name so every op runs against the seeded table.
        sql_exec = sql.replace("app_" + str(op.kwargs.get("model_name") or op.kwargs.get("name") or "sample").lower(), "app_sample")
        conn = sqlite3.connect(":memory:")
        try:
            _seed_sqlite(conn, rows)
            start = time.perf_counter()
            conn.execute(sql_exec)
            conn.commit()
            millis = (time.perf_counter() - start) * 1000
            timings.append(Timing(op.name, sql, rows, round(millis, 2), "sqlite-ephemeral"))
        except sqlite3.Error as exc:
            timings.append(Timing(op.name, sql, rows, -1, "sqlite-ephemeral", f"not executed: {exc}"))
        finally:
            conn.close()
    return timings


def _run_postgres(mig, rows, url):
    import psycopg  # optional dependency, only when DATABASE_URL is set

    timings = []
    with psycopg.connect(url, autocommit=True) as conn:
        for op in mig.operations:
            sql = _ddl_for(op)
            if not sql:
                continue
            sql_exec = sql.replace("app_" + str(op.kwargs.get("model_name") or op.kwargs.get("name") or "sample").lower(), "mg_sample")
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS mg_sample")
                cur.execute("CREATE TABLE mg_sample (id serial PRIMARY KEY, name text, email text)")
                cur.execute(
                    "INSERT INTO mg_sample (name, email) SELECT 'user'||g, 'user'||g||'@example.com' FROM generate_series(1,%s) g",
                    (rows,),
                )
                start = time.perf_counter()
                try:
                    cur.execute(sql_exec)
                    millis = (time.perf_counter() - start) * 1000
                    timings.append(Timing(op.name, sql, rows, round(millis, 2), "postgres-ephemeral"))
                except Exception as exc:
                    timings.append(Timing(op.name, sql, rows, -1, "postgres-ephemeral", f"not executed: {exc}"))
                cur.execute("DROP TABLE IF EXISTS mg_sample")
    return timings
