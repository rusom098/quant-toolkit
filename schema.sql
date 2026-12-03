-- Database schema for the snapshot history (SQLite, file: data/snapshots.db).
--
-- One "snapshot" = one run of the pipeline for one underlying (e.g. BTC) at one moment.
-- Each snapshot has several expirations, and each expiration has a density curve.
--
--   snapshots  1 ──< expirations 1 ──< densities
--
-- "IF NOT EXISTS" means running this file again does nothing to existing tables,
-- so collector.py can run it every time it starts.

-- 1) snapshots: one row per run and underlying.
--    captured_at is UTC time as text, e.g. "2026-12-03T21:40:00Z" (sorts correctly as text).
--    The UNIQUE rule stops the same snapshot from being saved twice.
CREATE TABLE IF NOT EXISTS snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    captured_at TEXT NOT NULL,          -- UTC time of the quotes
    source      TEXT NOT NULL,          -- e.g. "deribit"
    underlying  TEXT NOT NULL,          -- e.g. "BTC"
    spot        REAL NOT NULL,          -- underlying price at captured_at (USD)
    UNIQUE (source, underlying, captured_at)
);

-- 2) expirations: summary numbers for each expiration in a snapshot.
--    Prices are in USD; probabilities are between 0 and 1.
--    p_down_20 / p_up_20 = chance the price ends more than 20% below / above spot.
--    passed_checks = 1 if the density passed every sanity check, else 0.
CREATE TABLE IF NOT EXISTS expirations (
    snapshot_id   INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    expiration    TEXT NOT NULL,        -- date, e.g. "2026-12-25"
    days          REAL NOT NULL,        -- days from captured_at to expiry
    forward       REAL NOT NULL,
    mean          REAL,
    std           REAL,
    skew          REAL,
    p5            REAL,                 -- 5th percentile price
    p50           REAL,                 -- median price
    p95           REAL,                 -- 95th percentile price
    p_above_spot  REAL,
    p_down_20     REAL,
    p_up_20       REAL,
    passed_checks INTEGER NOT NULL,     -- 1 = yes, 0 = no
    PRIMARY KEY (snapshot_id, expiration)
);

-- 3) densities: the density curve itself, one row per strike.
--    density is probability per $1 of price (its area over all strikes is 1).
CREATE TABLE IF NOT EXISTS densities (
    snapshot_id INTEGER NOT NULL,
    expiration  TEXT NOT NULL,
    strike      REAL NOT NULL,
    density     REAL NOT NULL,
    PRIMARY KEY (snapshot_id, expiration, strike),
    FOREIGN KEY (snapshot_id, expiration)
        REFERENCES expirations(snapshot_id, expiration) ON DELETE CASCADE
);
