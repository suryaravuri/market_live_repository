
import json
import time
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd
import numpy as np

CANDLE_DIR = Path("data/live/candles")
EVENT_DIR = Path("data/live/events")
OUTPUT_DIR = Path("data/live/analysis")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

from live_market.watchlist import US_SYMBOLS as SYMBOLS

history = {}
offsets = {}


def initialize():
    for symbol in SYMBOLS:
        path = CANDLE_DIR / f"{symbol}_1min.csv"

        if not path.exists():
            print(f"{symbol}: Historical file missing")
            continue

        df = pd.read_csv(path)

        df["timestamp"] = pd.to_datetime(
            df["timestamp"], utc=True
        )

        history[symbol] = df.sort_values(
            "timestamp"
        ).tail(10000)

        print(
            f"{symbol}: Initialized "
            f"{len(history[symbol])} candles"
        )


def calculate_indicators(df):
    df = df.copy()
    close = df["close"]

    for period in [9, 20, 50, 200]:
        df[f"ema_{period}"] = close.ewm(
            span=period,
            adjust=False,
            min_periods=period
        ).mean()

    # RSI 14 using Wilder-style smoothing
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    rs = avg_gain / avg_loss
    df["rsi"] = 100 - (100 / (1 + rs))

    df.loc[
        (avg_gain == 0) & (avg_loss == 0), "rsi"
    ] = 50

    # MACD
    ema12 = close.ewm(
        span=12, adjust=False, min_periods=12
    ).mean()

    ema26 = close.ewm(
        span=26, adjust=False, min_periods=26
    ).mean()

    df["macd"] = ema12 - ema26

    df["macd_signal"] = df["macd"].ewm(
        span=9, adjust=False, min_periods=9
    ).mean()

    df["macd_histogram"] = (
        df["macd"] - df["macd_signal"]
    )

    # ATR
    previous_close = close.shift(1)

    true_range = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)

    df["atr"] = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    # Bollinger Bands
    middle = close.rolling(20).mean()
    std = close.rolling(20).std(ddof=0)

    df["bb_upper"] = middle + 2 * std
    df["bb_lower"] = middle - 2 * std

    # Preliminary support and resistance
    # Exclude the current candle.
    df["support"] = df["low"].shift(1).rolling(20).min()
    df["resistance"] = df["high"].shift(1).rolling(20).max()

    # Relative volume versus previous 20 candles
    average_volume = df["volume"].shift(1).rolling(20).mean()

    df["relative_volume"] = (
        df["volume"] / average_volume.replace(0, np.nan)
    )

    # Regular-session IEX VWAP
    local_time = df["timestamp"].dt.tz_convert(
        "America/New_York"
    )

    minutes = local_time.dt.hour * 60 + local_time.dt.minute
    regular = (minutes >= 570) & (minutes < 960)

    session = local_time.dt.date

    weighted_price = (
        df["vwap"] * df["volume"]
    ).where(regular)

    cumulative_value = weighted_price.groupby(
        session
    ).cumsum()

    cumulative_volume = df["volume"].where(
        regular
    ).groupby(session).cumsum()

    df["session_vwap"] = (
        cumulative_value /
        cumulative_volume.replace(0, np.nan)
    )

    return df


def numeric(value):
    if pd.isna(value) or not np.isfinite(value):
        return None

    return round(float(value), 4)


def publish(symbol):
    df = calculate_indicators(history[symbol])
    row = df.iloc[-1]

    trend = "INSUFFICIENT_DATA"

    if pd.notna(row["ema_50"]):
        if row["close"] > row["ema_20"] > row["ema_50"]:
            trend = "BULLISH"
        elif row["close"] < row["ema_20"] < row["ema_50"]:
            trend = "BEARISH"
        else:
            trend = "SIDEWAYS"

    summary = {
        "symbol": symbol,
        "market": "US",
        "feed": row["feed"],
        "timeframe": "1Min",
        "timestamp": row["timestamp"].isoformat(),
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "price": numeric(row["close"]),
        "trend": trend
    }

    fields = [
        "ema_9", "ema_20", "ema_50", "ema_200",
        "rsi", "macd", "macd_signal",
        "macd_histogram", "atr",
        "session_vwap", "support", "resistance",
        "relative_volume", "bb_upper", "bb_lower"
    ]

    for field in fields:
        summary[field] = numeric(row[field])

    path = OUTPUT_DIR / f"{symbol}_latest.json"
    temp = path.with_suffix(".tmp")

    temp.write_text(
        json.dumps(summary, indent=2, allow_nan=False),
        encoding="utf-8"
    )

    temp.replace(path)

    print(
        f"{symbol} | "
        f"Price: {summary['price']} | "
        f"RSI: {summary['rsi']} | "
        f"Trend: {trend}"
    )


def process_event(event):
    if event.get("event_type") != "bar":
        return None

    symbol = event.get("symbol")

    if symbol not in SYMBOLS:
        return None

    raw = event["raw"]

    candle = {
        "timestamp": pd.to_datetime(
            raw["t"], utc=True
        ),
        "symbol": symbol,
        "feed": event["feed"],
        "open": raw["o"],
        "high": raw["h"],
        "low": raw["l"],
        "close": raw["c"],
        "volume": raw["v"],
        "vwap": raw.get("vw"),
        "trade_count": raw.get("n")
    }

    existing = history.get(symbol)

    if existing is not None and not existing.empty:
        if existing.iloc[-1]["feed"] != event["feed"]:
            raise ValueError(
                f"{symbol}: Historical/live feed mismatch"
            )

    history[symbol] = pd.concat([
        existing if existing is not None else pd.DataFrame(),
        pd.DataFrame([candle])
    ], ignore_index=True)

    history[symbol] = (
        history[symbol]
        .drop_duplicates("timestamp", keep="last")
        .sort_values("timestamp")
        .tail(10000)
        .reset_index(drop=True)
    )

    return symbol


def read_events(path):
    changed = set()

    with path.open("rb") as file:
        file.seek(offsets.get(path, 0))

        while True:
            position = file.tell()
            line = file.readline()

            if not line or not line.endswith(b"\n"):
                offsets[path] = position
                break

            event = json.loads(line)

            symbol = process_event(event)

            if symbol:
                changed.add(symbol)

            offsets[path] = file.tell()

    return changed


def main():
    print(f"Trading Edge Live Analysis Engine | {len(SYMBOLS)} symbols")

    initialize()

    for symbol in history:
        if not history[symbol].empty:
            publish(symbol)

    try:
        while True:
            changed = set()

            today = datetime.now(timezone.utc)
            path = EVENT_DIR / f"alpaca_{today:%Y%m%d}.jsonl"

            if path.exists():
                changed.update(read_events(path))

            for symbol in sorted(changed):
                publish(symbol)

            time.sleep(2)

    except KeyboardInterrupt:
        print("Analysis engine stopped")


if __name__ == "__main__":
    main()
