
import sqlite3
import logging
import time

from pathlib import Path
from datetime import datetime, timezone, timedelta

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mplfinance as mpf
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data/live/candles/candles.db"

OUTPUT_DIR = ROOT / "data/live/charts"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SYMBOLS = ["SPY", "QQQ", "DIA", "NVDA", "AAPL", "TSLA"]

DISPLAY_CANDLES = 60
WARMUP_CANDLES = 300
REFRESH_INTERVAL = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("TradingEdge.Charts")


def load_candles(symbol):
    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(minutes=1)
    ).isoformat(timespec="seconds")

    query = """
        SELECT timestamp, open, high, low,
               close, volume, vwap
        FROM candles
        WHERE symbol = ?
          AND feed = 'iex'
          AND timestamp <= ?
        ORDER BY timestamp DESC
        LIMIT ?
    """

    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        df = pd.read_sql_query(
            query,
            conn,
            params=(
                symbol, cutoff, WARMUP_CANDLES
            )
        )

    if df.empty:
        return df

    df["timestamp"] = pd.to_datetime(
        df["timestamp"], utc=True
    )

    df = df.set_index("timestamp").sort_index()

    df.index = df.index.tz_convert(
        "America/New_York"
    )

    df = df.rename(columns={
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume"
    })

    return df


def calculate_indicators(df):
    df["EMA20"] = df["Close"].ewm(
        span=20,
        adjust=False,
        min_periods=20
    ).mean()

    df["EMA50"] = df["Close"].ewm(
        span=50,
        adjust=False,
        min_periods=50
    ).mean()

    df["Support"] = (
        df["Low"].shift(1).rolling(20).min()
    )

    df["Resistance"] = (
        df["High"].shift(1).rolling(20).max()
    )

    return df


def generate_chart(symbol, df):
    df = calculate_indicators(df.copy())

    chart = df.tail(DISPLAY_CANDLES)

    last = chart.iloc[-1]

    support = last["Support"]
    resistance = last["Resistance"]

    market_colors = mpf.make_marketcolors(
        up="#00D4AA",
        down="#FF5263",
        edge="inherit",
        wick="inherit",
        volume="inherit"
    )

    style = mpf.make_mpf_style(
        base_mpf_style="nightclouds",
        marketcolors=market_colors,
        facecolor="#111C2E",
        figcolor="#080F1C",
        gridcolor="#263449",
        rc={
            "font.size": 10,
            "axes.labelcolor": "#94A3B8",
            "xtick.color": "#94A3B8",
            "ytick.color": "#94A3B8"
        }
    )

    overlays = []

    for column, color in [
        ("EMA20", "#FBBF24"),
        ("EMA50", "#60A5FA")
    ]:
        if chart[column].notna().any():
            overlays.append(
                mpf.make_addplot(
                    chart[column],
                    color=color,
                    width=1.2
                )
            )

    levels = []
    colors = []

    if pd.notna(support):
        levels.append(float(support))
        colors.append("#00D4AA")

    if pd.notna(resistance):
        levels.append(float(resistance))
        colors.append("#FF5263")

    extra = {}

    if overlays:
        extra["addplot"] = overlays

    if levels:
        extra["hlines"] = {
            "hlines": levels,
            "colors": colors,
            "linestyle": "--",
            "linewidths": 1
        }

    timestamp = chart.index[-1]

    age = (
        pd.Timestamp.now(tz="UTC")
        - timestamp.tz_convert("UTC")
        - pd.Timedelta(minutes=1)
    ).total_seconds()

    status = "STALE" if age > 180 else "RECENT"

    title = (
        f"{symbol} | ${last['Close']:.2f}"
        f" | 1 MIN | IEX | {status}\n"
        f"Last bar: {timestamp:%Y-%m-%d %H:%M %Z}"
    )

    fig, axes = mpf.plot(
        chart,
        type="candle",
        style=style,
        volume=True,
        title=title,
        ylabel="Price ($)",
        ylabel_lower="Volume",
        figsize=(11, 7),
        datetime_format="%H:%M",
        xrotation=0,
        show_nontrading=False,
        returnfig=True,
        **extra
    )

    fig.subplots_adjust(top=0.85, bottom=0.16)

    if fig._suptitle is not None:
        fig._suptitle.set_visible(False)

    fig.suptitle(
        f"{symbol} | ${last['Close']:.2f} | 1 MIN",
        fontsize=20,
        fontweight="bold",
        color="#F1F5F9",
        y=0.97
    )

    fig.text(
        0.5, 0.90,
        f"Alpaca IEX | {status} | "
        f"{timestamp:%Y-%m-%d %H:%M %Z}",
        ha="center",
        color="#94A3B8",
        fontsize=11
    )

    fig.text(
        0.5, 0.025,
        "EMA20: Yellow | EMA50: Blue | "
        "Support: Green | Resistance: Red",
        ha="center",
        color="#94A3B8",
        fontsize=9
    )

    output = OUTPUT_DIR / f"{symbol}_latest.png"

    temporary = OUTPUT_DIR / f"{symbol}_tmp.png"

    try:
        fig.savefig(
            temporary,
            dpi=120,
            facecolor="#080F1C"
        )

        temporary.replace(output)

    finally:
        plt.close(fig)

    logger.info("Chart updated: %s", symbol)


def main():
    last_versions = {}

    logger.info("Trading Edge Chart Engine started")

    while True:
        for symbol in SYMBOLS:
            try:
                df = load_candles(symbol)

                if len(df) < 2:
                    continue

                latest = df.iloc[-1]

                age = (
                    pd.Timestamp.now(tz="UTC")
                    - df.index[-1].tz_convert("UTC")
                    - pd.Timedelta(minutes=1)
                ).total_seconds()

                version = (
                    df.index[-1],
                    tuple(latest),
                    age > 180
                )

                if last_versions.get(symbol) == version:
                    continue

                generate_chart(symbol, df)

                last_versions[symbol] = version

            except Exception as exc:
                logger.error(
                    "Chart error for %s: %s",
                    symbol, exc
                )

        time.sleep(REFRESH_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Chart engine stopped")
