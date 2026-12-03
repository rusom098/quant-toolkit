"""
Snapshot history: save pipeline results to SQLite and read them back.

The database file is data/snapshots.db and its tables are described in
schema.sql. collector.py WRITES to it (once a day, via GitHub Actions);
the Streamlit lab and the API only READ from it.

sqlite3 is part of Python, so nothing extra needs to be installed.
"""
import os
import sqlite3

import numpy as np
import pandas as pd

import implied_pdf as pdf

FOLDER = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(FOLDER, "data", "snapshots.db")
SCHEMA_PATH = os.path.join(FOLDER, "schema.sql")
DENSITY_STEP = 5            # keep every 5th density point (~100 per expiration) to keep the file small
MIN_SNAPSHOTS = 3           # the History chart needs at least this many snapshots


# Open the database. Foreign keys are off by default in SQLite, so we switch them on.
def connect(db_path=DB_PATH):
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# Create the tables if they do not exist yet (runs schema.sql).
def create_tables(connection):
    with open(SCHEMA_PATH, encoding="utf-8") as file:
        connection.executescript(file.read())


# ---------- Writing ----------

# Turn a numpy number (or NaN) into a plain Python float or None, which SQLite understands.
def to_sql_number(value):
    if value is None or np.isnan(value):
        return None
    return float(value)


# Save one analysed market as a snapshot. Everything happens in ONE transaction:
# if any insert fails, nothing from this snapshot is kept (no half-saved data).
# Returns the new snapshot id, or None if this exact snapshot was already saved.
def save_snapshot(connection, market, analysis, source, underlying):
    captured_at = market["as_of"].strftime("%Y-%m-%dT%H:%M:%SZ")
    with connection:  # "with" = commit at the end, or roll back on an error
        cursor = connection.execute(
            "INSERT OR IGNORE INTO snapshots (captured_at, source, underlying, spot) "
            "VALUES (?, ?, ?, ?)",
            (captured_at, source, underlying, float(analysis["spot"])))
        if cursor.rowcount == 0:  # same source/underlying/time already stored
            return None
        snapshot_id = cursor.lastrowid

        for r in analysis["results"]:
            if "density" not in r:
                continue  # not enough clean quotes for this expiration
            connection.execute(
                "INSERT INTO expirations (snapshot_id, expiration, days, forward, mean, std, skew, "
                "p5, p50, p95, p_above_spot, p_down_20, p_up_20, passed_checks) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (snapshot_id, r["expiration"], float(r["days"]), float(r["forward"]),
                 to_sql_number(r["mean"]), to_sql_number(r["std"]), to_sql_number(r["skew"]),
                 to_sql_number(r["p5"]), to_sql_number(r["p50"]), to_sql_number(r["p95"]),
                 to_sql_number(r["p_above_spot"]), to_sql_number(r["p_down_tail"]),
                 to_sql_number(r["p_up_tail"]), 0 if r["warnings"] else 1))

            # Every DENSITY_STEP-th point of the curve
            strikes = r["strikes"][::DENSITY_STEP]
            densities = r["density"][::DENSITY_STEP]
            rows = [(snapshot_id, r["expiration"], float(k), float(d))
                    for k, d in zip(strikes, densities)]
            connection.executemany(
                "INSERT INTO densities (snapshot_id, expiration, strike, density) "
                "VALUES (?, ?, ?, ?)", rows)
    return snapshot_id


# Count the rows in each table (used to check that a run wrote something).
def table_counts(connection):
    counts = {}
    for table in ["snapshots", "expirations", "densities"]:
        counts[table] = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return counts


# ---------- Reading ----------

# Underlyings that have at least one snapshot, e.g. ["BTC", "ETH"].
# Returns an empty list if the database file does not exist yet.
def list_underlyings(db_path=DB_PATH):
    if not os.path.exists(db_path):
        return []
    connection = connect(db_path)
    rows = connection.execute(
        "SELECT DISTINCT underlying FROM snapshots ORDER BY underlying").fetchall()
    connection.close()
    return [row[0] for row in rows]


# For each snapshot of one underlying, the expiration closest to `horizon_days`.
# Only expirations that passed the sanity checks, and within +-max_gap days of the horizon.
# ROW_NUMBER() numbers the expirations of each snapshot from closest (1) to farthest,
# and the outer query keeps number 1.
HISTORY_QUERY = """
SELECT captured_at, spot, expiration, days, forward, p5, p50, p95, p_down_20, p_up_20
FROM (
    SELECT s.captured_at, s.spot, e.*,
           ROW_NUMBER() OVER (PARTITION BY s.id ORDER BY ABS(e.days - :horizon)) AS closeness
    FROM snapshots AS s
    JOIN expirations AS e ON e.snapshot_id = s.id
    WHERE s.underlying = :underlying
      AND e.passed_checks = 1
      AND ABS(e.days - :horizon) <= :max_gap
)
WHERE closeness = 1
ORDER BY captured_at
"""


# History table for one underlying and horizon (see HISTORY_QUERY). Empty if no database.
def load_history(underlying, horizon_days, max_gap=10, db_path=DB_PATH):
    columns = ["captured_at", "spot", "expiration", "days", "forward",
               "p5", "p50", "p95", "p_down_20", "p_up_20"]
    if not os.path.exists(db_path):
        return pd.DataFrame(columns=columns)
    connection = connect(db_path)
    table = pd.read_sql_query(HISTORY_QUERY, connection, params={
        "underlying": underlying, "horizon": horizon_days, "max_gap": max_gap})
    connection.close()
    table["captured_at"] = pd.to_datetime(table["captured_at"])
    return table
