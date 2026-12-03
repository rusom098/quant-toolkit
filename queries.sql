-- Example queries for data/snapshots.db (tables explained in schema.sql).
-- Run one in a terminal:   python run_query.py 1
-- or paste it into any SQLite tool (e.g. "DB Browser for SQLite").

-- Query 1: How many snapshots do we have per underlying, and over what dates?
-- GROUP BY makes one row per underlying; MIN/MAX give the first and last capture time.
SELECT underlying,
       COUNT(*)         AS snapshots,
       MIN(captured_at) AS first_capture,
       MAX(captured_at) AS last_capture
FROM snapshots
GROUP BY underlying;

-- Query 2: 30-day crash probability per day this month (BTC).
-- For each day, take the passed expiration closest to 30 days (ROW_NUMBER = 1)
-- and show the chance of a drop of more than 20%. If there are several snapshots
-- on one day, the day's average is shown.
SELECT DATE(captured_at)          AS day,
       ROUND(AVG(p_down_20) * 100, 2) AS crash_prob_pct
FROM (
    SELECT s.captured_at, e.p_down_20,
           ROW_NUMBER() OVER (PARTITION BY s.id ORDER BY ABS(e.days - 30)) AS closeness
    FROM snapshots s
    JOIN expirations e ON e.snapshot_id = s.id
    WHERE s.underlying = 'BTC'
      AND e.passed_checks = 1
      AND captured_at >= STRFTIME('%Y-%m-01', 'now')   -- first day of this month
)
WHERE closeness = 1
GROUP BY day
ORDER BY day;

-- Query 3: Latest snapshot for each underlying, with every expiration's 90% range.
-- The subquery finds each underlying's newest snapshot id.
SELECT s.underlying, s.captured_at, ROUND(s.spot, 2) AS spot,
       e.expiration, ROUND(e.days, 1) AS days,
       ROUND(e.p5, 2) AS p5, ROUND(e.p95, 2) AS p95,
       e.passed_checks
FROM snapshots s
JOIN expirations e ON e.snapshot_id = s.id
WHERE s.id IN (SELECT MAX(id) FROM snapshots GROUP BY underlying)
ORDER BY s.underlying, e.days;

-- Query 4: How often does each underlying pass the sanity checks?
-- AVG of a 0/1 column = share of ones.
SELECT s.underlying,
       COUNT(*)                                AS expirations_checked,
       SUM(e.passed_checks)                    AS passed,
       ROUND(AVG(e.passed_checks) * 100, 1)    AS pass_rate_pct
FROM snapshots s
JOIN expirations e ON e.snapshot_id = s.id
GROUP BY s.underlying;

-- Query 5: Is the stored density really a probability distribution?
-- Riemann sum of density * strike spacing per curve; should be close to 1
-- (slightly below, because only every 5th point is stored).
-- LAG gives the previous row's strike inside the same curve.
SELECT snapshot_id, expiration, ROUND(SUM(area), 4) AS total_probability
FROM (
    SELECT snapshot_id, expiration,
           density * (strike - LAG(strike) OVER (PARTITION BY snapshot_id, expiration
                                                 ORDER BY strike)) AS area
    FROM densities
)
GROUP BY snapshot_id, expiration
ORDER BY snapshot_id, expiration
LIMIT 10;
