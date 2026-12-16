import sqlite3

DB = "data/live/futures/futures.db"

with sqlite3.connect(DB) as conn:

    print("=" * 80)
    print("TRADING EDGE - FUTURES DATABASE VALIDATION")
    print("=" * 80)

    print("\n1. Instrument coverage")

    rows = conn.execute("""
        SELECT
            alias,
            COUNT(*) AS candles,
            COUNT(DISTINCT instrument_id) AS contracts,
            MIN(ts) AS first_candle,
            MAX(ts) AS last_candle
        FROM candles
        GROUP BY alias
        ORDER BY alias
    """).fetchall()

    for row in rows:
        print(*row, sep=" | ")

    print("\nTotal instruments:", len(rows))

    print("\n2. Duplicate candles")

    duplicates = conn.execute("""
        SELECT COUNT(*) FROM (
            SELECT
                alias, ts,
                publisher_id, instrument_id
            FROM candles
            GROUP BY
                alias, ts,
                publisher_id, instrument_id
            HAVING COUNT(*) > 1
        )
    """).fetchone()[0]

    print("Duplicate groups:", duplicates)

    print("\n3. Invalid OHLC records")

    invalid = conn.execute("""
        SELECT COUNT(*)
        FROM candles
        WHERE high < low
           OR high < open
           OR high < close
           OR low > open
           OR low > close
           OR volume < 0
    """).fetchone()[0]

    print("Invalid OHLC records:", invalid)

    print("\n4. Missing values")

    missing = conn.execute("""
        SELECT COUNT(*)
        FROM candles
        WHERE alias IS NULL
           OR ts IS NULL
           OR publisher_id IS NULL
           OR instrument_id IS NULL
           OR open IS NULL
           OR high IS NULL
           OR low IS NULL
           OR close IS NULL
           OR volume IS NULL
    """).fetchone()[0]

    print("Records with missing values:", missing)

    print("\n5. Multiple contract mappings")

    transitions = conn.execute("""
        SELECT
            alias,
            COUNT(DISTINCT instrument_id)
        FROM candles
        GROUP BY alias
        HAVING COUNT(DISTINCT instrument_id) > 1
    """).fetchall()

    if transitions:
        for row in transitions:
            print(*row, sep=" | ")
    else:
        print("No multiple contract mappings found")

    print("\n6. Database integrity")

    print(conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0])

    print("\nVALIDATION COMPLETED")