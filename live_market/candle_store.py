
import csv
import json
import time
import math
import sqlite3
import logging

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]

CANDLE_DIR = ROOT / "data/live/candles"
EVENT_DIR = ROOT / "data/live/events"

DB_PATH = CANDLE_DIR / "candles.db"

SYMBOLS = {"SPY", "QQQ", "DIA", "NVDA", "AAPL", "TSLA"}

POLL_INTERVAL = 2
BATCH_SIZE = 20000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge.CandleStore")

UPSERT = """
INSERT INTO candles (
    symbol, timestamp, open, high, low,
    close, volume, vwap, trade_count, feed
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(symbol, timestamp, feed)
DO UPDATE SET
    open = excluded.open,
    high = excluded.high,
    low = excluded.low,
    close = excluded.close,
    volume = excluded.volume,
    vwap = excluded.vwap,
    trade_count = excluded.trade_count
"""


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)

    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS candles (
            symbol TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume REAL NOT NULL,
            vwap REAL,
            trade_count INTEGER,
            feed TEXT NOT NULL,
            PRIMARY KEY(symbol, timestamp, feed)
        );

        CREATE TABLE IF NOT EXISTS checkpoints (
            filename TEXT PRIMARY KEY,
            offset INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS imports (
            filename TEXT PRIMARY KEY
        );
    """)

    return conn


def normalize_timestamp(value):
    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:
        raise ValueError("Missing timezone")

    return timestamp.astimezone(
        timezone.utc
    ).isoformat(timespec="seconds")


def candle_row(symbol, timestamp, o, h, l, c,
               volume, vwap, count, feed="iex"):

    prices = [float(v) for v in (o, h, l, c)]
    volume = float(volume)

    if not all(math.isfinite(v) for v in prices):
        raise ValueError("Invalid price")

    if min(prices) <= 0:
        raise ValueError("Non-positive price")

    if not math.isfinite(volume) or volume < 0:
        raise ValueError("Invalid volume")

    if prices[1] < max(prices):
        raise ValueError("Invalid high")

    if prices[2] > min(prices):
        raise ValueError("Invalid low")

    return (
        symbol,
        normalize_timestamp(timestamp),
        *prices,
        volume,
        float(vwap) if vwap not in (None, "") else None,
        int(count) if count not in (None, "") else None,
        feed
    )


def import_historical(conn):
    for path in sorted(CANDLE_DIR.glob("*_1min.csv")):

        imported = conn.execute(
            "SELECT 1 FROM imports WHERE filename = ?",
            (path.name,)
        ).fetchone()

        if imported:
            continue

        rows = []

        with path.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:

            for item in csv.DictReader(file):
                try:
                    if item["symbol"] not in SYMBOLS:
                        continue

                    rows.append(candle_row(
                        item["symbol"],
                        item["timestamp"],
                        item["open"],
                        item["high"],
                        item["low"],
                        item["close"],
                        item["volume"],
                        item.get("vwap"),
                        item.get("trade_count"),
                        item.get("feed", "iex")
                    ))

                except (ValueError, KeyError, TypeError):
                    logger.warning(
                        "Invalid historical candle: %s",
                        path.name
                    )

        with conn:
            conn.executemany(
                UPSERT.replace(
                    "DO UPDATE SET", "DO UPDATE SET", 1
                ).split("DO UPDATE SET")[0] + "DO NOTHING",
                rows
            )

            conn.execute(
                "INSERT INTO imports VALUES (?)",
                (path.name,)
            )

        logger.info(
            "Historical candles imported: %s | %s rows",
            path.name, len(rows)
        )


def parse_event(line):
    event = json.loads(line)

    raw = event.get("raw")

    if not isinstance(raw, dict):
        raw = event

    event_type = raw.get("T")

    # Completed bars and updated bars only.
    if event_type not in ("b", "u"):
        return None

    symbol = raw.get("S")

    if symbol not in SYMBOLS:
        return None

    return candle_row(
        symbol,
        raw["t"],
        raw["o"],
        raw["h"],
        raw["l"],
        raw["c"],
        raw["v"],
        raw.get("vw"),
        raw.get("n"),
        "iex"
    )


def process_file(conn, path):
    checkpoint = conn.execute(
        "SELECT offset FROM checkpoints WHERE filename = ?",
        (path.name,)
    ).fetchone()

    offset = checkpoint[0] if checkpoint else 0

    if offset > path.stat().st_size:
        logger.warning("File truncated: %s", path.name)
        offset = 0

    rows = []
    scanned = 0

    with path.open("rb") as file:
        file.seek(offset)

        for _ in range(BATCH_SIZE):
            position = file.tell()
            line = file.readline()

            if not line:
                break

            # Do not consume a partially written JSON line.
            if not line.endswith(b"\n"):
                file.seek(position)
                break

            scanned += 1

            try:
                row = parse_event(line)

                if row is not None:
                    rows.append(row)

            except (
                ValueError, KeyError, TypeError,
                UnicodeDecodeError
            ):
                continue

        new_offset = file.tell()

    if new_offset != offset:
        # Save candles and checkpoint atomically.
        with conn:
            conn.executemany(UPSERT, rows)

            conn.execute("""
                INSERT INTO checkpoints(filename, offset)
                VALUES (?, ?)
                ON CONFLICT(filename)
                DO UPDATE SET offset = excluded.offset
            """, (path.name, new_offset))

    if rows:
        logger.info(
            "Live candles: %s | Events scanned: %s",
            len(rows), scanned
        )

    return scanned


def main():
    CANDLE_DIR.mkdir(parents=True, exist_ok=True)

    conn = connect()

    try:
        import_historical(conn)

        logger.info("Candle store started: %s", DB_PATH)

        while True:
            try:
                backlog = False

                for path in sorted(
                    EVENT_DIR.glob("alpaca_*.jsonl")
                ):
                    scanned = process_file(conn, path)

                    if scanned == BATCH_SIZE:
                        backlog = True

                time.sleep(
                    0.05 if backlog else POLL_INTERVAL
                )

            except (OSError, sqlite3.Error) as exc:
                logger.error("Candle store error: %s", exc)
                time.sleep(5)

    except KeyboardInterrupt:
        logger.info("Candle store stopped")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
