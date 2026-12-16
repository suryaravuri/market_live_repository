
import sqlite3

DB = "data/live/futures/futures.db"

conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)

print("=" * 80)
print("TRADING EDGE - HISTORICAL CONTRACT AUDIT")
print("=" * 80)

query = """
WITH contracts AS (
    SELECT
        alias,
        publisher_id,
        instrument_id,
        MIN(ts) AS first_candle,
        MAX(ts) AS last_candle,
        COUNT(*) AS candles
    FROM candles
    GROUP BY alias, publisher_id, instrument_id
),
audit AS (
    SELECT
        c.*,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM contract_definitions d
                WHERE d.publisher_id = c.publisher_id
                  AND d.instrument_id = c.instrument_id
            ) THEN 1 ELSE 0
        END AS has_definition,
        CASE
            WHEN EXISTS (
                SELECT 1
                FROM contract_definitions d
                WHERE d.publisher_id = c.publisher_id
                  AND d.instrument_id = c.instrument_id
                  AND julianday(d.ts_recv)
                      <= julianday(c.first_candle)
                  AND julianday(d.ts_event)
                      <= julianday(c.first_candle)
            ) THEN 1 ELSE 0
        END AS point_in_time
    FROM contracts c
)
SELECT
    alias,
    COUNT(*) AS contracts,
    SUM(has_definition) AS available,
    COUNT(*) - SUM(has_definition) AS missing,
    SUM(point_in_time) AS point_in_time_available,
    COUNT(*) - SUM(point_in_time) AS pit_missing
FROM audit
GROUP BY alias
ORDER BY alias
"""

rows = conn.execute(query).fetchall()

print(
    f"{'Alias':12}"
    f"{'Contracts':>10}"
    f"{'Available':>11}"
    f"{'Missing':>10}"
    f"{'PIT OK':>10}"
    f"{'PIT Missing':>13}"
)

print("-" * 66)

totals = [0, 0, 0, 0, 0]

for alias, contracts, available, missing, pit, pit_missing in rows:
    print(
        f"{alias:12}"
        f"{contracts:>10}"
        f"{available:>11}"
        f"{missing:>10}"
        f"{pit:>10}"
        f"{pit_missing:>13}"
    )

    for i, value in enumerate(
        [contracts, available, missing, pit, pit_missing]
    ):
        totals[i] += value

print("-" * 66)
print(f"{'TOTAL':12}" + "".join(
    f"{value:>{width}}"
    for value, width in zip(totals, [10, 11, 10, 10, 13])
))

print("\nDEFINITION TABLE")
print(conn.execute("""
    SELECT COUNT(*), MIN(ts_recv), MAX(ts_recv)
    FROM contract_definitions
""").fetchone())

print("\nSTATISTICS TABLE")
print(conn.execute("""
    SELECT COUNT(*), MIN(ts_recv), MAX(ts_recv)
    FROM statistics_events
""").fetchone())

print("\nDUPLICATE ALIAS TIMESTAMPS")
print(conn.execute("""
    SELECT COUNT(*)
    FROM (
        SELECT alias, ts
        FROM candles
        GROUP BY alias, ts
        HAVING COUNT(*) > 1
    )
""").fetchone()[0])

conn.close()

print("\nAUDIT COMPLETED")
